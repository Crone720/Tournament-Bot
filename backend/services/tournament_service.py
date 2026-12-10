from __future__ import annotations

import secrets
from datetime import UTC, datetime
from typing import Any

from core.constants import (
    ALLOWED_STATUS_TRANSITIONS,
    DEFAULT_ACCENT_COLOR,
    LOCKED_STRUCTURE_STATUSES,
    BracketType,
    MatchFormat,
    ScheduledTaskType,
    SeedingMode,
    SyncTaskType,
    TournamentStatus,
    TournamentType,
)
from core.exceptions import (
    InvalidStateTransitionError,
    NotFoundError,
    ValidationError,
)
from core.time_parser import ensure_utc
from core.validators import (
    validate_non_empty,
    validate_team_size,
    validate_url,
)
from database.models.system import ScheduledTask, SpreadsheetSyncTask
from database.models.tournament import Tournament, TournamentSettings
from database.repositories.guild_repo import GuildRepository
from database.repositories.system_repo import (
    AuditLogRepository,
    ScheduledTaskRepository,
    SpreadsheetSyncRepository,
)
from database.repositories.tournament_repo import TournamentRepository
from database.session import DatabaseManager


class TournamentService:


    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    @staticmethod
    def _generate_public_code() -> str:
        return f"TRN-{secrets.token_hex(3).upper()}"

    async def create_tournament(
        self,
        *,
        guild_id: int,
        guild_name: str,
        author_id: int,
        author_name: str,
        name: str,
        description: str,
        rules: str,
        prize_pool: str,
        tournament_type: TournamentType,
        team_size: int = 1,
        substitutes_count: int = 0,
        match_format: MatchFormat,
        bracket_type: BracketType,
        top_image_url: str | None = None,
        bottom_image_url: str | None = None,
        thumbnail_url: str | None = None,
        embed_color: int | None = None,
        winners_count: int = 1,
    ) -> Tournament:
        clean_name = validate_non_empty(name, "Название турнира", max_length=200)
        clean_desc = validate_non_empty(description, "Описание", max_length=4000)
        clean_rules = validate_non_empty(rules, "Правила", max_length=4000)
        clean_prize = validate_non_empty(
            prize_pool.replace("\\n", "\n"), "Призовой фонд", max_length=1000
        )
        if not (1 <= winners_count <= 16):
            raise ValidationError("Количество победителей должно быть от 1 до 16.")

        resolved_team_size = 1
        resolved_subs = 0
        if tournament_type == TournamentType.GROUP:
            resolved_team_size = validate_team_size(team_size)
            if not (0 <= substitutes_count <= 10):
                raise ValidationError("Количество запасных должно быть от 0 до 10.")
            resolved_subs = substitutes_count

        top_url = validate_url(top_image_url or "", "Верхнее изображение", optional=True)
        bottom_url = validate_url(bottom_image_url or "", "Нижнее изображение", optional=True)
        thumb_url = validate_url(thumbnail_url or "", "Thumbnail", optional=True)
        color = embed_color if embed_color is not None else DEFAULT_ACCENT_COLOR

        async with self._db.transaction() as session:
            guild_repo = GuildRepository(session)
            tourn_repo = TournamentRepository(session)
            audit = AuditLogRepository(session)

            guild = await guild_repo.get_or_create(guild_id, guild_name)
            public_code = self._generate_public_code()
            while await tourn_repo.get_by_public_code(public_code) is not None:
                public_code = self._generate_public_code()

            tournament = Tournament(
                public_code=public_code,
                guild_id=guild_id,
                author_id=author_id,
                author_name=author_name,
                name=clean_name,
                description=clean_desc,
                rules=clean_rules,
                prize_pool=clean_prize,
                top_image_url=top_url,
                bottom_image_url=bottom_url,
                thumbnail_url=thumb_url,
                embed_color=color,
                tournament_type=tournament_type,
                team_size=resolved_team_size,
                substitutes_count=resolved_subs,
                match_format=match_format,
                bracket_type=bracket_type,
                status=TournamentStatus.DRAFT,
            )
            await tourn_repo.add(tournament)

            t_settings = TournamentSettings(
                tournament_id=tournament.id,
                winners_count=winners_count,
                allow_team_leave=guild.settings.allow_team_leave,
                invitation_expire_hours=guild.settings.invitation_expire_hours,
                google_spreadsheet_id=guild.settings.google_spreadsheet_id,
            )
            await tourn_repo.add_settings(t_settings)
            tournament.settings = t_settings

            await audit.log(
                guild_id=guild_id,
                tournament_id=tournament.id,
                actor_user_id=author_id,
                action="tournament.created",
                new_value={
                    "public_code": public_code,
                    "name": clean_name,
                    "type": tournament_type.value,
                    "team_size": resolved_team_size,
                    "match_format": match_format.value,
                    "bracket_type": bracket_type.value,
                },
            )
            return tournament

    async def get_tournament(self, tournament_id: int) -> Tournament:
        async with self._db.session() as session:
            repo = TournamentRepository(session)
            tournament = await repo.get_with_settings(tournament_id)
            if tournament is None:
                raise NotFoundError(f"Турнир #{tournament_id} не найден.")
            return tournament

    async def list_tournaments(
        self,
        guild_id: int,
        *,
        page: int = 1,
        page_size: int = 5,
    ) -> tuple[list[tuple[Tournament, int]], int]:

        async with self._db.session() as session:
            repo = TournamentRepository(session)
            items, total = await repo.list_by_guild(guild_id, page=page, page_size=page_size)
            enriched: list[tuple[Tournament, int]] = []
            for t in items:
                count = await repo.count_active_registrations(t.id)
                enriched.append((t, count))
            return enriched, total

    async def count_active_registrations(self, tournament_id: int) -> int:
        async with self._db.session() as session:
            return await TournamentRepository(session).count_active_registrations(tournament_id)

    async def update_tournament(
        self,
        tournament_id: int,
        actor_user_id: int,
        *,
        name: str | None = None,
        description: str | None = None,
        rules: str | None = None,
        prize_pool: str | None = None,
        top_image_url: str | None = None,
        bottom_image_url: str | None = None,
        thumbnail_url: str | None = None,
        embed_color: int | None = None,
        tournament_type: TournamentType | None = None,
        team_size: int | None = None,
        substitutes_count: int | None = None,
        match_format: MatchFormat | None = None,
        bracket_type: BracketType | None = None,
        seeding_mode: SeedingMode | None = None,
        max_registrations: int | None = None,
        auto_accept_registrations: bool | None = None,
        winners_count: int | None = None,
    ) -> Tournament:
        async with self._db.transaction() as session:
            repo = TournamentRepository(session)
            audit = AuditLogRepository(session)
            tournament = await repo.get_with_settings(tournament_id)
            if tournament is None:
                raise NotFoundError(f"Турнир #{tournament_id} не найден.")

            old_val: dict[str, Any] = {}
            new_val: dict[str, Any] = {}

            is_locked = tournament.status in LOCKED_STRUCTURE_STATUSES
            has_registrations = (await repo.count_active_registrations(tournament_id)) > 0

            if name is not None:
                clean = validate_non_empty(name, "Название турнира", max_length=200)
                old_val["name"] = tournament.name
                tournament.name = clean
                new_val["name"] = clean

            if description is not None:
                clean = validate_non_empty(description, "Описание", max_length=4000)
                old_val["description"] = tournament.description
                tournament.description = clean
                new_val["description"] = clean

            if rules is not None:
                clean = validate_non_empty(rules, "Правила", max_length=4000)
                old_val["rules"] = tournament.rules
                tournament.rules = clean
                new_val["rules"] = clean

            if prize_pool is not None:
                clean = validate_non_empty(
                    prize_pool.replace("\\n", "\n"), "Призовой фонд", max_length=1000
                )
                old_val["prize_pool"] = tournament.prize_pool
                tournament.prize_pool = clean
                new_val["prize_pool"] = clean

            if top_image_url is not None:
                url = validate_url(top_image_url, "Верхнее изображение", optional=True)
                old_val["top_image_url"] = tournament.top_image_url
                tournament.top_image_url = url
                new_val["top_image_url"] = url

            if bottom_image_url is not None:
                url = validate_url(bottom_image_url, "Нижнее изображение", optional=True)
                old_val["bottom_image_url"] = tournament.bottom_image_url
                tournament.bottom_image_url = url
                new_val["bottom_image_url"] = url

            if thumbnail_url is not None:
                url = validate_url(thumbnail_url, "Thumbnail", optional=True)
                old_val["thumbnail_url"] = tournament.thumbnail_url
                tournament.thumbnail_url = url
                new_val["thumbnail_url"] = url

            if embed_color is not None:
                old_val["embed_color"] = tournament.embed_color
                tournament.embed_color = embed_color
                new_val["embed_color"] = embed_color

            if tournament_type is not None and tournament_type != tournament.tournament_type:
                if is_locked or has_registrations:
                    raise InvalidStateTransitionError(
                        "Нельзя изменить тип турнира после появления заявок или старта турнира."
                    )
                old_val["tournament_type"] = tournament.tournament_type.value
                tournament.tournament_type = tournament_type
                if tournament_type == TournamentType.SOLO:
                    tournament.team_size = 1
                elif team_size is not None:
                    tournament.team_size = validate_team_size(team_size)
                elif tournament.team_size < 2:
                    tournament.team_size = 2
                new_val["tournament_type"] = tournament_type.value

            if team_size is not None and tournament.tournament_type == TournamentType.GROUP:
                validated_size = validate_team_size(team_size)
                if validated_size != tournament.team_size:
                    if is_locked or has_registrations:
                        raise InvalidStateTransitionError(
                            "Нельзя изменить размер команды после появления заявок или старта турнира."
                        )
                    old_val["team_size"] = tournament.team_size
                    tournament.team_size = validated_size
                    new_val["team_size"] = validated_size

            if substitutes_count is not None and tournament.tournament_type == TournamentType.GROUP:
                if not (0 <= substitutes_count <= 10):
                    raise ValidationError("Количество запасных должно быть от 0 до 10.")
                if substitutes_count != tournament.substitutes_count:
                    old_val["substitutes_count"] = tournament.substitutes_count
                    tournament.substitutes_count = substitutes_count
                    new_val["substitutes_count"] = substitutes_count

            if match_format is not None and match_format != tournament.match_format:
                if is_locked:
                    raise InvalidStateTransitionError(
                        "Нельзя изменить формат матчей после начала турнира."
                    )
                old_val["match_format"] = tournament.match_format.value
                tournament.match_format = match_format
                new_val["match_format"] = match_format.value

            if bracket_type is not None and bracket_type != tournament.bracket_type:
                if is_locked:
                    raise InvalidStateTransitionError(
                        "Нельзя изменить тип турнирной сетки после начала турнира."
                    )
                old_val["bracket_type"] = tournament.bracket_type.value
                tournament.bracket_type = bracket_type
                new_val["bracket_type"] = bracket_type.value

            if tournament.settings is not None:
                if seeding_mode is not None:
                    old_val["seeding_mode"] = tournament.settings.seeding_mode.value
                    tournament.settings.seeding_mode = seeding_mode
                    new_val["seeding_mode"] = seeding_mode.value
                if max_registrations is not None:
                    if max_registrations < 2:
                        raise ValidationError("Лимит участников должен быть не меньше 2.")
                    old_val["max_registrations"] = tournament.settings.max_registrations
                    tournament.settings.max_registrations = max_registrations
                    new_val["max_registrations"] = max_registrations
                if auto_accept_registrations is not None:
                    old_val["auto_accept_registrations"] = (
                        tournament.settings.auto_accept_registrations
                    )
                    tournament.settings.auto_accept_registrations = auto_accept_registrations
                    new_val["auto_accept_registrations"] = auto_accept_registrations
                if winners_count is not None:
                    if not (1 <= winners_count <= 16):
                        raise ValidationError("Количество победителей должно быть от 1 до 16.")
                    old_val["winners_count"] = tournament.settings.winners_count
                    tournament.settings.winners_count = winners_count
                    new_val["winners_count"] = winners_count

            if new_val:
                await audit.log(
                    guild_id=tournament.guild_id,
                    tournament_id=tournament.id,
                    actor_user_id=actor_user_id,
                    action="tournament.updated",
                    old_value=old_val,
                    new_value=new_val,
                )

            return tournament

    async def transition_status(
        self,
        tournament_id: int,
        target_status: TournamentStatus,
        actor_user_id: int,
        *,
        reason: str | None = None,
    ) -> Tournament:
        async with self._db.transaction() as session:
            repo = TournamentRepository(session)
            audit = AuditLogRepository(session)
            sync_repo = SpreadsheetSyncRepository(session)
            sched_repo = ScheduledTaskRepository(session)

            tournament = await repo.get_with_settings(tournament_id)
            if tournament is None:
                raise NotFoundError(f"Турнир #{tournament_id} не найден.")

            current = tournament.status
            if current == target_status:
                return tournament

            allowed = ALLOWED_STATUS_TRANSITIONS.get(current, frozenset())
            if target_status not in allowed:
                raise InvalidStateTransitionError(
                    f"Недопустимый переход статуса турнира: {current.value} -> {target_status.value}."
                )

            tournament.status = target_status
            if target_status == TournamentStatus.COMPLETED:
                tournament.completed_at = datetime.now(UTC)

            if target_status in {
                TournamentStatus.REGISTRATION_CLOSED,
                TournamentStatus.CANCELLED,
                TournamentStatus.COMPLETED,
            }:
                await sched_repo.cancel_for_tournament(
                    tournament.id,
                    task_types=[ScheduledTaskType.CLOSE_REGISTRATION],
                )

            if target_status in {TournamentStatus.CANCELLED, TournamentStatus.COMPLETED}:
                await sched_repo.cancel_for_tournament(tournament.id)

            await audit.log(
                guild_id=tournament.guild_id,
                tournament_id=tournament.id,
                actor_user_id=actor_user_id,
                action="tournament.status_changed",
                old_value={"status": current.value},
                new_value={"status": target_status.value, "reason": reason},
            )

            await sync_repo.add(
                SpreadsheetSyncTask(
                    tournament_id=tournament.id,
                    task_type=SyncTaskType.FULL_SYNC,
                )
            )
            return tournament

    async def open_registration(
        self,
        tournament_id: int,
        actor_user_id: int,
        *,
        registration_end_at: datetime,
        start_at: datetime,
        channel_id: int,
        message_id: int | None = None,
        now: datetime | None = None,
    ) -> Tournament:
        reg_end_utc = ensure_utc(registration_end_at)
        start_utc = ensure_utc(start_at)
        current_now = ensure_utc(now) if now else datetime.now(UTC)

        if reg_end_utc <= current_now:
            raise ValidationError("Дата окончания приёма заявок должна быть в будущем.")
        if start_utc <= current_now:
            raise ValidationError("Дата начала турнира не может быть в прошлом.")
        if reg_end_utc >= start_utc:
            raise ValidationError(
                "Дата окончания приёма заявок должна быть раньше даты начала турнира."
            )

        async with self._db.transaction() as session:
            repo = TournamentRepository(session)
            audit = AuditLogRepository(session)
            sched_repo = ScheduledTaskRepository(session)

            tournament = await repo.get_with_settings(tournament_id)
            if tournament is None:
                raise NotFoundError(f"Турнир #{tournament_id} не найден.")

            allowed = ALLOWED_STATUS_TRANSITIONS.get(tournament.status, frozenset())
            if (
                tournament.status != TournamentStatus.REGISTRATION_OPEN
                and TournamentStatus.REGISTRATION_OPEN not in allowed
            ):
                raise InvalidStateTransitionError(
                    f"Нельзя открыть регистрацию из статуса {tournament.status.value}."
                )

            old_status = tournament.status.value
            tournament.status = TournamentStatus.REGISTRATION_OPEN
            tournament.registration_end_at = reg_end_utc
            tournament.start_at = start_utc
            tournament.published_channel_id = channel_id
            if message_id is not None:
                tournament.published_message_id = message_id


            await sched_repo.cancel_for_tournament(
                tournament.id,
                task_types=[
                    ScheduledTaskType.CLOSE_REGISTRATION,
                    ScheduledTaskType.START_TOURNAMENT,
                ],
            )
            await sched_repo.add(
                ScheduledTask(
                    tournament_id=tournament.id,
                    task_type=ScheduledTaskType.CLOSE_REGISTRATION,
                    run_at=reg_end_utc,
                )
            )
            await sched_repo.add(
                ScheduledTask(
                    tournament_id=tournament.id,
                    task_type=ScheduledTaskType.START_TOURNAMENT,
                    run_at=start_utc,
                )
            )

            await audit.log(
                guild_id=tournament.guild_id,
                tournament_id=tournament.id,
                actor_user_id=actor_user_id,
                action="tournament.registration_opened",
                old_value={"status": old_status},
                new_value={
                    "status": tournament.status.value,
                    "registration_end_at": reg_end_utc.isoformat(),
                    "start_at": start_utc.isoformat(),
                    "channel_id": channel_id,
                    "message_id": message_id,
                },
            )
            return tournament

    async def set_published_message(
        self, tournament_id: int, channel_id: int, message_id: int
    ) -> Tournament:
        async with self._db.transaction() as session:
            repo = TournamentRepository(session)
            tournament = await repo.get_with_settings(tournament_id)
            if tournament is None:
                raise NotFoundError(f"Турнир #{tournament_id} не найден.")
            tournament.published_channel_id = channel_id
            tournament.published_message_id = message_id
            return tournament

    async def set_spreadsheet_id(
        self,
        tournament_id: int,
        actor_user_id: int,
        spreadsheet_id: str,
    ) -> Tournament:

        async with self._db.transaction() as session:
            repo = TournamentRepository(session)
            audit = AuditLogRepository(session)
            tournament = await repo.get_with_settings(tournament_id)
            if tournament is None:
                raise NotFoundError(f"Турнир #{tournament_id} не найден.")
            if tournament.settings is None:
                t_settings = TournamentSettings(
                    tournament_id=tournament.id,
                    google_spreadsheet_id=spreadsheet_id,
                )
                await repo.add_settings(t_settings)
                tournament.settings = t_settings
                old_sid = None
            else:
                old_sid = tournament.settings.google_spreadsheet_id
                tournament.settings.google_spreadsheet_id = spreadsheet_id

            await audit.log(
                guild_id=tournament.guild_id,
                tournament_id=tournament.id,
                actor_user_id=actor_user_id,
                action="tournament.spreadsheet_linked",
                old_value={"google_spreadsheet_id": old_sid},
                new_value={"google_spreadsheet_id": spreadsheet_id},
            )
            return tournament

    async def delete_tournament(self, tournament_id: int, actor_user_id: int) -> str:
        async with self._db.transaction() as session:
            repo = TournamentRepository(session)
            audit = AuditLogRepository(session)
            tournament = await repo.get_with_settings(tournament_id)
            if tournament is None:
                raise NotFoundError(f"Турнир #{tournament_id} не найден.")
            name = tournament.name
            guild_id = tournament.guild_id

            await audit.log(
                guild_id=guild_id,
                tournament_id=None,
                actor_user_id=actor_user_id,
                action="tournament.deleted",
                old_value={
                    "tournament_id": tournament_id,
                    "public_code": tournament.public_code,
                    "name": name,
                },
            )
            await repo.delete(tournament)
            return name
