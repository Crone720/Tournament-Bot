from __future__ import annotations

from typing import Any

from core.constants import (
    RegistrationStatus,
    SyncTaskType,
    TournamentStatus,
    TournamentType,
)
from core.exceptions import (
    CapacityExceededError,
    ConflictError,
    NotFoundError,
    ValidationError,
)
from core.validators import (
    parse_rating_number,
    validate_age,
    validate_non_empty,
    validate_timezone_str,
    validate_url,
)
from database.models.participant import Registration, TournamentParticipant
from database.models.system import SpreadsheetSyncTask
from database.repositories.participant_repo import (
    ParticipantRepository,
    RegistrationRepository,
    TeamRepository,
)
from database.repositories.system_repo import (
    AuditLogRepository,
    SpreadsheetSyncRepository,
)
from database.repositories.tournament_repo import TournamentRepository
from database.session import DatabaseManager


REJECTABLE_FIELDS: dict[str, str] = {
    "team_name": "Название команды",
    "avatar_url": "Аватар команды",
    "full_name": "Имя капитана / игрока",
    "game_nick": "Игровой ник",
    "rank_mmr": "Ранг / MMR / ELO",
    "profile_url": "Ссылка на игровой профиль",
}


class RegistrationService:


    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    async def register_solo(
        self,
        *,
        tournament_id: int,
        user_id: int,
        username: str,
        full_name: str,
        age: int | str,
        game_nick: str,
        timezone_str: str,
        profile_url: str,
        rank_mmr: str,
        agreed_to_rules: bool,
    ) -> Registration:
        if not agreed_to_rules:
            raise ValidationError("Для участия необходимо согласиться с правилами турнира.")

        clean_name = validate_non_empty(full_name, "Имя", max_length=128)
        clean_age = validate_age(age)
        clean_nick = validate_non_empty(game_nick, "Игровой ник", max_length=128)
        clean_tz = validate_timezone_str(timezone_str)
        clean_url = validate_url(profile_url, "Ссылка на игровой профиль", optional=False)
        assert clean_url is not None
        clean_rank = validate_non_empty(rank_mmr, "Ранг / MMR / ELO", max_length=128)

        async with self._db.transaction() as session:
            t_repo = TournamentRepository(session)
            r_repo = RegistrationRepository(session)
            p_repo = ParticipantRepository(session)
            team_repo = TeamRepository(session)
            audit = AuditLogRepository(session)
            sync_repo = SpreadsheetSyncRepository(session)

            tournament = await t_repo.get_with_settings(tournament_id)
            if tournament is None:
                raise NotFoundError(f"Турнир #{tournament_id} не найден.")
            if tournament.tournament_type != TournamentType.SOLO:
                raise ValidationError("Этот турнир командный. Используйте регистрацию команды.")
            if tournament.status != TournamentStatus.REGISTRATION_OPEN:
                raise ValidationError("Приём заявок на этот турнир сейчас закрыт.")

            existing = await r_repo.get_active_by_user(tournament_id, user_id)
            if existing is not None:
                raise ConflictError("Вы уже зарегистрированы на этот турнир.")

            if await team_repo.get_member_in_tournament(tournament_id, user_id) is not None:
                raise ConflictError("Вы уже участвуете в этом турнире.")

            if tournament.settings and tournament.settings.max_registrations is not None:
                current_count = await t_repo.count_active_registrations(tournament_id)
                if current_count >= tournament.settings.max_registrations:
                    raise CapacityExceededError("Достигнут лимит заявок на турнир.")

            auto_accept = bool(
                tournament.settings and tournament.settings.auto_accept_registrations
            )
            initial_status = (
                RegistrationStatus.ACCEPTED if auto_accept else RegistrationStatus.PENDING
            )

            reg = Registration(
                tournament_id=tournament_id,
                user_id=user_id,
                username=username,
                team_id=None,
                full_name=clean_name,
                age=clean_age,
                game_nick=clean_nick,
                timezone=clean_tz,
                profile_url=clean_url,
                rank_mmr=clean_rank,
                agreed_to_rules=True,
                status=initial_status,
            )
            await r_repo.add(reg)

            if auto_accept:
                await p_repo.add(
                    TournamentParticipant(
                        tournament_id=tournament_id,
                        registration_id=reg.id,
                        user_id=user_id,
                        team_id=None,
                        display_name=clean_nick,
                        rating_value=parse_rating_number(clean_rank),
                    )
                )

            await audit.log(
                guild_id=tournament.guild_id,
                tournament_id=tournament_id,
                actor_user_id=user_id,
                action="registration.created",
                new_value={
                    "registration_id": reg.id,
                    "user_id": user_id,
                    "game_nick": clean_nick,
                    "status": initial_status.value,
                },
            )
            await sync_repo.add(
                SpreadsheetSyncTask(
                    tournament_id=tournament_id,
                    task_type=(
                        SyncTaskType.FULL_SYNC if auto_accept else SyncTaskType.SYNC_APPLICATIONS
                    ),
                )
            )
            return reg

    async def review_registration(
        self,
        registration_id: int,
        new_status: RegistrationStatus,
        actor_user_id: int,
        *,
        note: str | None = None,
    ) -> Registration:

        async with self._db.transaction() as session:
            r_repo = RegistrationRepository(session)
            p_repo = ParticipantRepository(session)
            t_repo = TournamentRepository(session)
            audit = AuditLogRepository(session)
            sync_repo = SpreadsheetSyncRepository(session)

            reg = await r_repo.get_with_team(registration_id)
            if reg is None:
                raise NotFoundError(f"Заявка #{registration_id} не найдена.")

            tournament = await t_repo.get_with_settings(reg.tournament_id)
            if tournament is None:
                raise NotFoundError(f"Турнир #{reg.tournament_id} не найден.")

            old_status = reg.status
            reg.status = new_status
            if note is not None:
                reg.admin_note = note

            participant = await p_repo.get_by_registration(reg.id)
            if new_status == RegistrationStatus.ACCEPTED:
                display_name = reg.team.name if reg.team is not None else reg.game_nick
                rating = parse_rating_number(reg.rank_mmr)
                if participant is None:
                    await p_repo.add(
                        TournamentParticipant(
                            tournament_id=reg.tournament_id,
                            registration_id=reg.id,
                            user_id=None if reg.team_id else reg.user_id,
                            team_id=reg.team_id,
                            display_name=display_name,
                            rating_value=rating,
                            is_disqualified=False,
                        )
                    )
                else:
                    participant.is_disqualified = False
                    participant.display_name = display_name
                    participant.rating_value = rating
            elif new_status == RegistrationStatus.DISQUALIFIED:
                if participant is not None:
                    participant.is_disqualified = True
            elif (
                new_status in {RegistrationStatus.REJECTED, RegistrationStatus.WITHDRAWN}
                and participant is not None
            ):
                if tournament.status == TournamentStatus.IN_PROGRESS:
                    participant.is_disqualified = True
                else:
                    await p_repo.delete(participant)

            await audit.log(
                guild_id=tournament.guild_id,
                tournament_id=reg.tournament_id,
                actor_user_id=actor_user_id,
                action="registration.status_changed",
                old_value={"registration_id": reg.id, "status": old_status.value},
                new_value={"registration_id": reg.id, "status": new_status.value, "note": note},
            )
            await sync_repo.add(
                SpreadsheetSyncTask(
                    tournament_id=reg.tournament_id,
                    task_type=SyncTaskType.FULL_SYNC,
                )
            )
            return reg

    async def edit_registration(
        self,
        registration_id: int,
        actor_user_id: int,
        *,
        full_name: str | None = None,
        age: int | str | None = None,
        game_nick: str | None = None,
        timezone_str: str | None = None,
        profile_url: str | None = None,
        rank_mmr: str | None = None,
    ) -> Registration:

        async with self._db.transaction() as session:
            r_repo = RegistrationRepository(session)
            p_repo = ParticipantRepository(session)
            t_repo = TournamentRepository(session)
            audit = AuditLogRepository(session)
            sync_repo = SpreadsheetSyncRepository(session)

            reg = await r_repo.get_with_team(registration_id)
            if reg is None:
                raise NotFoundError(f"Заявка #{registration_id} не найдена.")

            tournament = await t_repo.get_with_settings(reg.tournament_id)
            old_val: dict[str, Any] = {}
            new_val: dict[str, Any] = {}

            if full_name is not None:
                val = validate_non_empty(full_name, "Имя", max_length=128)
                old_val["full_name"] = reg.full_name
                reg.full_name = val
                new_val["full_name"] = val
            if age is not None:
                val_age = validate_age(age)
                old_val["age"] = reg.age
                reg.age = val_age
                new_val["age"] = val_age
            if game_nick is not None:
                val = validate_non_empty(game_nick, "Игровой ник", max_length=128)
                old_val["game_nick"] = reg.game_nick
                reg.game_nick = val
                new_val["game_nick"] = val
            if timezone_str is not None:
                val = validate_timezone_str(timezone_str)
                old_val["timezone"] = reg.timezone
                reg.timezone = val
                new_val["timezone"] = val
            if profile_url is not None:
                val_url = validate_url(profile_url, "Ссылка на профиль", optional=False)
                assert val_url is not None
                old_val["profile_url"] = reg.profile_url
                reg.profile_url = val_url
                new_val["profile_url"] = val_url
            if rank_mmr is not None:
                val = validate_non_empty(rank_mmr, "Ранг / MMR / ELO", max_length=128)
                old_val["rank_mmr"] = reg.rank_mmr
                reg.rank_mmr = val
                new_val["rank_mmr"] = val

            participant = await p_repo.get_by_registration(reg.id)
            if participant is not None:
                if reg.team_id is None and game_nick is not None:
                    participant.display_name = reg.game_nick
                if rank_mmr is not None:
                    participant.rating_value = parse_rating_number(reg.rank_mmr)

            if new_val:
                await audit.log(
                    guild_id=tournament.guild_id if tournament else None,
                    tournament_id=reg.tournament_id,
                    actor_user_id=actor_user_id,
                    action="registration.edited",
                    old_value=old_val,
                    new_value=new_val,
                )
                await sync_repo.add(
                    SpreadsheetSyncTask(
                        tournament_id=reg.tournament_id,
                        task_type=SyncTaskType.FULL_SYNC,
                    )
                )
            return reg

    async def get_registration(self, registration_id: int) -> Registration:
        async with self._db.session() as session:
            reg = await RegistrationRepository(session).get_with_team(registration_id)
            if reg is None:
                raise NotFoundError(f"Заявка #{registration_id} не найдена.")
            return reg

    async def list_registrations(
        self,
        tournament_id: int,
        *,
        status: RegistrationStatus | None = None,
    ) -> list[Registration]:
        async with self._db.session() as session:
            return await RegistrationRepository(session).list_by_tournament(
                tournament_id, status=status
            )

    @staticmethod
    def get_field_current_value(reg: Registration, field_key: str) -> str:
        if field_key == "team_name":
            return reg.team.name if reg.team else ""
        if field_key == "avatar_url":
            return (reg.team.avatar_url or "") if reg.team else ""
        return str(getattr(reg, field_key, "") or "")

    async def request_field_fix(
        self,
        registration_id: int,
        field_key: str,
        actor_user_id: int,
        *,
        reason: str | None = None,
    ) -> tuple[Registration, str, str]:

        if field_key not in REJECTABLE_FIELDS:
            raise ValidationError(f"Неизвестное поле для отклонения: {field_key}")

        async with self._db.transaction() as session:
            r_repo = RegistrationRepository(session)
            t_repo = TournamentRepository(session)
            audit = AuditLogRepository(session)

            reg = await r_repo.get_with_team(registration_id)
            if reg is None:
                raise NotFoundError(f"Заявка #{registration_id} не найдена.")
            if field_key in {"team_name", "avatar_url"} and reg.team is None:
                raise ValidationError("Этот пункт доступен только для командной заявки.")

            reg.pending_fix_field = field_key
            reg.pending_fix_reason = reason.strip() if reason else None
            reg.status = RegistrationStatus.PENDING

            tournament = await t_repo.get_with_settings(reg.tournament_id)
            await audit.log(
                guild_id=tournament.guild_id if tournament else None,
                tournament_id=reg.tournament_id,
                actor_user_id=actor_user_id,
                action="registration.field_rejected",
                new_value={
                    "registration_id": reg.id,
                    "field": field_key,
                    "reason": reg.pending_fix_reason,
                },
            )
            current_val = self.get_field_current_value(reg, field_key)
            return reg, current_val, REJECTABLE_FIELDS[field_key]

    async def apply_field_fix(
        self,
        registration_id: int,
        actor_user_id: int,
        field_key: str,
        new_value: str,
    ) -> Registration:

        if field_key not in REJECTABLE_FIELDS:
            raise ValidationError(f"Неизвестное поле: {field_key}")

        async with self._db.transaction() as session:
            r_repo = RegistrationRepository(session)
            team_repo = TeamRepository(session)
            t_repo = TournamentRepository(session)
            p_repo = ParticipantRepository(session)
            audit = AuditLogRepository(session)
            sync_repo = SpreadsheetSyncRepository(session)

            reg = await r_repo.get_with_team(registration_id)
            if reg is None:
                raise NotFoundError(f"Заявка #{registration_id} не найдена.")
            if reg.user_id != actor_user_id:
                raise ValidationError("Исправлять заявку может только её автор / капитан команды.")

            old_val = self.get_field_current_value(reg, field_key)

            if field_key == "team_name":
                if reg.team is None:
                    raise ValidationError("Команда не найдена.")
                clean = validate_non_empty(new_value, "Название команды", max_length=120)
                existing = await team_repo.get_by_name(reg.tournament_id, clean)
                if existing is not None and existing.id != reg.team.id:
                    raise ConflictError(f"Команда «{clean}» уже существует в этом турнире.")
                reg.team.name = clean
                participant = await p_repo.get_by_registration(reg.id)
                if participant is not None:
                    participant.display_name = clean
            elif field_key == "avatar_url":
                if reg.team is None:
                    raise ValidationError("Команда не найдена.")
                clean_url = validate_url(new_value, "Аватар команды", optional=False)
                assert clean_url is not None
                reg.team.avatar_url = clean_url
            elif field_key == "full_name":
                reg.full_name = validate_non_empty(new_value, "Имя", max_length=128)
            elif field_key == "game_nick":
                reg.game_nick = validate_non_empty(new_value, "Игровой ник", max_length=128)
                if reg.team:
                    for m in reg.team.members:
                        if m.user_id == actor_user_id:
                            m.game_nick = reg.game_nick
            elif field_key == "rank_mmr":
                reg.rank_mmr = validate_non_empty(new_value, "Ранг / MMR / ELO", max_length=128)
                if reg.team:
                    for m in reg.team.members:
                        if m.user_id == actor_user_id:
                            m.rank_mmr = reg.rank_mmr
            elif field_key == "profile_url":
                clean_url = validate_url(new_value, "Ссылка на профиль", optional=False)
                assert clean_url is not None
                reg.profile_url = clean_url
                if reg.team:
                    for m in reg.team.members:
                        if m.user_id == actor_user_id:
                            m.profile_url = clean_url

            reg.pending_fix_field = None
            reg.pending_fix_reason = None
            reg.status = RegistrationStatus.PENDING

            tournament = await t_repo.get_with_settings(reg.tournament_id)
            await audit.log(
                guild_id=tournament.guild_id if tournament else None,
                tournament_id=reg.tournament_id,
                actor_user_id=actor_user_id,
                action="registration.field_fixed_resubmitted",
                old_value={"field": field_key, "value": old_val},
                new_value={"field": field_key, "value": new_value.strip()},
            )
            await sync_repo.add(
                SpreadsheetSyncTask(
                    tournament_id=reg.tournament_id,
                    task_type=SyncTaskType.FULL_SYNC,
                )
            )
            return reg
