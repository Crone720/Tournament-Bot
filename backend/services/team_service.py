from __future__ import annotations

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
from database.models.participant import (
    Registration,
    Team,
    TeamMember,
    TournamentParticipant,
)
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


class TeamService:


    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    async def create_team_with_captain(
        self,
        *,
        tournament_id: int,
        captain_user_id: int,
        captain_username: str,
        team_name: str,
        full_name: str,
        age: int | str,
        game_nick: str,
        timezone_str: str,
        profile_url: str,
        rank_mmr: str,
        agreed_to_rules: bool,
    ) -> Team:
        if not agreed_to_rules:
            raise ValidationError(
                "Для создания команды необходимо согласиться с правилами турнира."
            )

        clean_team_name = validate_non_empty(team_name, "Название команды", max_length=120)
        clean_name = validate_non_empty(full_name, "Имя", max_length=128)
        clean_age = validate_age(age)
        clean_nick = validate_non_empty(game_nick, "Игровой ник", max_length=128)
        clean_tz = validate_timezone_str(timezone_str)
        clean_url = validate_url(profile_url, "Ссылка на игровой профиль", optional=False)
        assert clean_url is not None
        clean_rank = validate_non_empty(rank_mmr, "Ранг / MMR / ELO", max_length=128)

        async with self._db.transaction() as session:
            t_repo = TournamentRepository(session)
            team_repo = TeamRepository(session)
            r_repo = RegistrationRepository(session)
            p_repo = ParticipantRepository(session)
            audit = AuditLogRepository(session)
            sync_repo = SpreadsheetSyncRepository(session)

            tournament = await t_repo.get_with_settings(tournament_id)
            if tournament is None:
                raise NotFoundError(f"Турнир #{tournament_id} не найден.")
            if tournament.tournament_type != TournamentType.GROUP:
                raise ValidationError(
                    "Этот турнир индивидуальный (Solo), создание команд недоступно."
                )
            if tournament.status != TournamentStatus.REGISTRATION_OPEN:
                raise ValidationError("Приём заявок на этот турнир сейчас закрыт.")

            existing_member = await team_repo.get_member_in_tournament(
                tournament_id, captain_user_id
            )
            if existing_member is not None:
                old_team = await team_repo.get_full(existing_member.team_id)
                if old_team and old_team.registration and old_team.registration.status in {
                    RegistrationStatus.REJECTED,
                    RegistrationStatus.WITHDRAWN,
                }:
                    await team_repo.delete(old_team)
                else:
                    raise ConflictError("Вы уже состоите в команде этого турнира.")
            if await r_repo.get_active_by_user(tournament_id, captain_user_id) is not None:
                raise ConflictError("Вы уже зарегистрированы на этот турнир.")
            if await team_repo.get_by_name(tournament_id, clean_team_name) is not None:
                raise ConflictError(f"Команда «{clean_team_name}» уже существует в этом турнире.")

            if tournament.settings and tournament.settings.max_registrations is not None:
                current_count = await t_repo.count_active_registrations(tournament_id)
                if current_count >= tournament.settings.max_registrations:
                    raise CapacityExceededError("Достигнут лимит команд на турнир.")

            team = Team(
                tournament_id=tournament_id,
                name=clean_team_name,
                captain_user_id=captain_user_id,
                captain_username=captain_username,
                max_members=tournament.team_size,
            )
            await team_repo.add(team)

            captain_member = TeamMember(
                team_id=team.id,
                tournament_id=tournament_id,
                user_id=captain_user_id,
                username=captain_username,
                is_captain=True,
                full_name=clean_name,
                age=clean_age,
                game_nick=clean_nick,
                timezone=clean_tz,
                profile_url=clean_url,
                rank_mmr=clean_rank,
            )
            await team_repo.add_member(captain_member)

            auto_accept = bool(
                tournament.settings and tournament.settings.auto_accept_registrations
            )
            initial_status = (
                RegistrationStatus.ACCEPTED if auto_accept else RegistrationStatus.PENDING
            )
            reg = Registration(
                tournament_id=tournament_id,
                user_id=captain_user_id,
                username=captain_username,
                team_id=team.id,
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
                        user_id=None,
                        team_id=team.id,
                        display_name=clean_team_name,
                        rating_value=parse_rating_number(clean_rank),
                    )
                )

            await audit.log(
                guild_id=tournament.guild_id,
                tournament_id=tournament_id,
                actor_user_id=captain_user_id,
                action="team.created",
                new_value={
                    "team_id": team.id,
                    "team_name": clean_team_name,
                    "captain_user_id": captain_user_id,
                    "registration_id": reg.id,
                },
            )
            await sync_repo.add(
                SpreadsheetSyncTask(
                    tournament_id=tournament_id,
                    task_type=SyncTaskType.FULL_SYNC,
                )
            )
            full_team = await team_repo.get_full(team.id)
            assert full_team is not None
            return full_team

    async def get_team(self, team_id: int) -> Team:
        async with self._db.session() as session:
            team = await TeamRepository(session).get_full(team_id)
            if team is None:
                raise NotFoundError(f"Команда #{team_id} не найдена.")
            return team

    async def get_user_team(self, tournament_id: int, user_id: int) -> Team | None:
        async with self._db.session() as session:
            repo = TeamRepository(session)
            member = await repo.get_member_in_tournament(tournament_id, user_id)
            if member is None:
                return None
            team = await repo.get_full(member.team_id)
            if team is None:
                return None

            if team.registration and team.registration.status in {
                RegistrationStatus.REJECTED,
                RegistrationStatus.WITHDRAWN,
            }:
                return None
            return team

    async def set_member_role_tag(
        self,
        team_id: int,
        captain_user_id: int,
        target_user_id: int,
        role_tag: str,
    ) -> Team:

        clean_tag = role_tag.strip()[:64] or None
        async with self._db.transaction() as session:
            team_repo = TeamRepository(session)
            t_repo = TournamentRepository(session)
            audit = AuditLogRepository(session)
            sync_repo = SpreadsheetSyncRepository(session)

            team = await team_repo.get_full(team_id)
            if team is None:
                raise NotFoundError(f"Команда #{team_id} не найдена.")
            if team.captain_user_id != captain_user_id:
                raise ValidationError("Только капитан команды может задавать теги игрокам.")

            member = next((m for m in team.members if m.user_id == target_user_id), None)
            if member is None:
                raise NotFoundError("Игрок не найден в составе команды.")

            old_tag = member.role_tag
            member.role_tag = clean_tag

            t = await t_repo.get_with_settings(team.tournament_id)
            await audit.log(
                guild_id=t.guild_id if t else None,
                tournament_id=team.tournament_id,
                actor_user_id=captain_user_id,
                action="team.member_tag_updated",
                old_value={"team_id": team_id, "user_id": target_user_id, "role_tag": old_tag},
                new_value={"team_id": team_id, "user_id": target_user_id, "role_tag": clean_tag},
            )
            await sync_repo.add(
                SpreadsheetSyncTask(
                    tournament_id=team.tournament_id,
                    task_type=SyncTaskType.FULL_SYNC,
                )
            )
            await session.refresh(team, ["members"])
            return team

    async def kick_member(
        self,
        team_id: int,
        captain_user_id: int,
        target_user_id: int,
    ) -> tuple[Team, str]:

        async with self._db.transaction() as session:
            team_repo = TeamRepository(session)
            t_repo = TournamentRepository(session)
            audit = AuditLogRepository(session)
            sync_repo = SpreadsheetSyncRepository(session)

            team = await team_repo.get_full(team_id)
            if team is None:
                raise NotFoundError(f"Команда #{team_id} не найдена.")
            if team.captain_user_id != captain_user_id:
                raise ValidationError("Только капитан команды может исключать игроков.")
            if target_user_id == captain_user_id:
                raise ValidationError("Капитан не может исключить самого себя. Используйте «Покинуть команду».")

            t = await t_repo.get_with_settings(team.tournament_id)
            if t and t.status not in {
                TournamentStatus.REGISTRATION_OPEN,
                TournamentStatus.REGISTRATION_CLOSED,
            }:
                raise ValidationError("Нельзя исключать игроков после старта турнира.")

            member = next((m for m in team.members if m.user_id == target_user_id), None)
            if member is None:
                raise NotFoundError("Игрок не найден в составе команды.")

            kicked_nick = member.game_nick
            team.members.remove(member)
            await team_repo.remove_member(member)

            await audit.log(
                guild_id=t.guild_id if t else None,
                tournament_id=team.tournament_id,
                actor_user_id=captain_user_id,
                action="team.member_kicked",
                old_value={"team_id": team_id, "user_id": target_user_id, "game_nick": kicked_nick},
            )
            await sync_repo.add(
                SpreadsheetSyncTask(
                    tournament_id=team.tournament_id,
                    task_type=SyncTaskType.FULL_SYNC,
                )
            )
            await session.refresh(team, ["members"])
            return team, kicked_nick

    async def set_team_avatar(
        self,
        team_id: int,
        captain_user_id: int,
        avatar_url: str,
    ) -> Team:

        clean_url = validate_url(avatar_url, "Аватар команды", optional=False)
        assert clean_url is not None
        async with self._db.transaction() as session:
            team_repo = TeamRepository(session)
            t_repo = TournamentRepository(session)
            audit = AuditLogRepository(session)

            team = await team_repo.get_full(team_id)
            if team is None:
                raise NotFoundError(f"Команда #{team_id} не найдена.")
            if team.captain_user_id != captain_user_id:
                raise ValidationError("Только капитан может изменять аватар команды.")

            old_url = team.avatar_url
            team.avatar_url = clean_url
            t = await t_repo.get_with_settings(team.tournament_id)
            await audit.log(
                guild_id=t.guild_id if t else None,
                tournament_id=team.tournament_id,
                actor_user_id=captain_user_id,
                action="team.avatar_updated",
                old_value={"team_id": team_id, "avatar_url": old_url},
                new_value={"team_id": team_id, "avatar_url": clean_url},
            )
            return team

    async def review_team_member(
        self,
        team_id: int,
        member_id: int,
        new_status: RegistrationStatus,
        actor_user_id: int,
    ) -> TeamMember:

        async with self._db.transaction() as session:
            team_repo = TeamRepository(session)
            t_repo = TournamentRepository(session)
            audit = AuditLogRepository(session)
            sync_repo = SpreadsheetSyncRepository(session)

            team = await team_repo.get_full(team_id)
            if team is None:
                raise NotFoundError(f"Команда #{team_id} не найдена.")
            member = next((m for m in team.members if m.id == member_id), None)
            if member is None:
                raise NotFoundError(f"Участник #{member_id} не найден в команде #{team_id}.")

            old_status = member.member_status
            member.member_status = new_status
            t = await t_repo.get_with_settings(team.tournament_id)
            await audit.log(
                guild_id=t.guild_id if t else None,
                tournament_id=team.tournament_id,
                actor_user_id=actor_user_id,
                action="team.member_status_changed",
                old_value={"team_id": team_id, "member_id": member_id, "status": old_status.value},
                new_value={"team_id": team_id, "member_id": member_id, "status": new_status.value},
            )
            await sync_repo.add(
                SpreadsheetSyncTask(
                    tournament_id=team.tournament_id,
                    task_type=SyncTaskType.FULL_SYNC,
                )
            )
            return member

    async def update_team_message(self, team_id: int, channel_id: int, message_id: int) -> None:
        async with self._db.transaction() as session:
            team = await TeamRepository(session).get_by_id(team_id)
            if team is not None:
                team.team_message_channel_id = channel_id
                team.team_message_id = message_id

    async def leave_team(self, team_id: int, user_id: int) -> tuple[Team | None, bool]:

        async with self._db.transaction() as session:
            team_repo = TeamRepository(session)
            t_repo = TournamentRepository(session)
            audit = AuditLogRepository(session)
            sync_repo = SpreadsheetSyncRepository(session)

            team = await team_repo.get_full(team_id)
            if team is None:
                raise NotFoundError(f"Команда #{team_id} не найдена.")

            tournament = await t_repo.get_with_settings(team.tournament_id)
            if tournament is None:
                raise NotFoundError(f"Турнир #{team.tournament_id} не найден.")

            if tournament.status not in {
                TournamentStatus.REGISTRATION_OPEN,
                TournamentStatus.REGISTRATION_CLOSED,
            }:
                raise ValidationError("Покидать команду после старта турнира запрещено.")

            if tournament.settings and not tournament.settings.allow_team_leave:
                raise ValidationError("Правилами этого турнира запрещён выход из команды.")

            member = next((m for m in team.members if m.user_id == user_id), None)
            if member is None:
                raise ValidationError("Вы не состоите в этой команде.")

            was_captain = member.is_captain
            team.members.remove(member)
            await team_repo.remove_member(member)
            remaining = list(team.members)

            disbanded = False
            if not remaining:
                if team.registration is not None:
                    team.registration.status = RegistrationStatus.WITHDRAWN
                await team_repo.delete(team)
                disbanded = True
            elif was_captain:
                new_captain = remaining[0]
                new_captain.is_captain = True
                team.captain_user_id = new_captain.user_id
                team.captain_username = new_captain.username

            await audit.log(
                guild_id=tournament.guild_id,
                tournament_id=team.tournament_id,
                actor_user_id=user_id,
                action="team.member_left",
                old_value={"team_id": team_id, "user_id": user_id},
                new_value={"disbanded": disbanded},
            )
            await sync_repo.add(
                SpreadsheetSyncTask(
                    tournament_id=team.tournament_id,
                    task_type=SyncTaskType.FULL_SYNC,
                )
            )
            if disbanded:
                return None, True
            updated = await team_repo.get_full(team_id)
            return updated, False
