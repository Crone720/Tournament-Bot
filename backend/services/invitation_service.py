from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta

from core.constants import (
    DEFAULT_INVITATION_EXPIRE_HOURS,
    InvitationStatus,
    ScheduledTaskType,
    SyncTaskType,
    TournamentStatus,
)
from core.exceptions import (
    CapacityExceededError,
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
    ValidationError,
)
from core.time_parser import ensure_utc
from core.validators import (
    validate_age,
    validate_non_empty,
    validate_timezone_str,
    validate_url,
)
from database.models.participant import Team, TeamInvitation, TeamMember
from database.models.system import ScheduledTask, SpreadsheetSyncTask
from database.repositories.guild_repo import GuildRepository
from database.repositories.participant_repo import (
    InvitationRepository,
    RegistrationRepository,
    TeamRepository,
)
from database.repositories.system_repo import (
    AuditLogRepository,
    ScheduledTaskRepository,
    SpreadsheetSyncRepository,
)
from database.repositories.tournament_repo import TournamentRepository
from database.session import DatabaseManager


class InvitationService:


    def __init__(self, db: DatabaseManager) -> None:
        self._db = db
        self._team_locks: dict[int, asyncio.Lock] = {}

    def _get_team_lock(self, team_id: int) -> asyncio.Lock:
        lock = self._team_locks.get(team_id)
        if lock is None:
            lock = asyncio.Lock()
            self._team_locks[team_id] = lock
        return lock

    async def create_invitation(
        self,
        *,
        team_id: int,
        inviter_user_id: int,
        invitee_user_id: int,
        invitee_username: str,
        now: datetime | None = None,
    ) -> TeamInvitation:
        current_now = ensure_utc(now) if now else datetime.now(UTC)

        async with self._get_team_lock(team_id), self._db.transaction() as session:
            team_repo = TeamRepository(session)
            inv_repo = InvitationRepository(session)
            r_repo = RegistrationRepository(session)
            t_repo = TournamentRepository(session)
            sched_repo = ScheduledTaskRepository(session)
            audit = AuditLogRepository(session)

            team = await team_repo.get_full(team_id)
            if team is None:
                raise NotFoundError(f"Команда #{team_id} не найдена.")

            if team.captain_user_id != inviter_user_id:
                raise PermissionDeniedError("Только капитан команды может отправлять приглашения.")

            if invitee_user_id == inviter_user_id:
                raise ValidationError("Нельзя пригласить самого себя.")

            tournament = await t_repo.get_with_settings(team.tournament_id)
            if tournament is None:
                raise NotFoundError(f"Турнир #{team.tournament_id} не найден.")
            guild_settings = await GuildRepository(session).get_settings(tournament.guild_id)
            if guild_settings is not None and not guild_settings.invitations_enabled:
                raise ValidationError("Приглашения в команды отключены в настройках этого сервера.")
            if tournament.status != TournamentStatus.REGISTRATION_OPEN:
                raise ValidationError("Приём заявок закрыт — приглашения недоступны.")

            total_capacity = team.max_members + (tournament.substitutes_count or 0)
            if len(team.members) >= total_capacity:
                raise CapacityExceededError("В команде уже максимальное количество участников (включая запасных).")

            if await team_repo.get_member_in_tournament(team.tournament_id, invitee_user_id):
                raise ConflictError("Этот игрок уже состоит в команде данного турнира.")

            if await r_repo.get_active_by_user(team.tournament_id, invitee_user_id):
                raise ConflictError("Этот игрок уже зарегистрирован на данный турнир.")

            existing = await inv_repo.get_pending_for_user_in_team(team_id, invitee_user_id)
            if existing is not None:
                if ensure_utc(existing.expires_at) > current_now:
                    raise ConflictError("Этому игроку уже отправлено активное приглашение.")
                existing.status = InvitationStatus.EXPIRED

            expire_hours = (
                tournament.settings.invitation_expire_hours
                if tournament.settings
                else DEFAULT_INVITATION_EXPIRE_HOURS
            )
            expires_at = current_now + timedelta(hours=expire_hours)

            invitation = TeamInvitation(
                tournament_id=team.tournament_id,
                team_id=team_id,
                inviter_user_id=inviter_user_id,
                invitee_user_id=invitee_user_id,
                invitee_username=invitee_username,
                status=InvitationStatus.PENDING,
                expires_at=expires_at,
            )
            await inv_repo.add(invitation)

            await sched_repo.add(
                ScheduledTask(
                    tournament_id=team.tournament_id,
                    task_type=ScheduledTaskType.EXPIRE_INVITATION,
                    run_at=expires_at,
                    payload={"invitation_id": invitation.id},
                )
            )
            await audit.log(
                guild_id=tournament.guild_id,
                tournament_id=team.tournament_id,
                actor_user_id=inviter_user_id,
                action="invitation.created",
                new_value={
                    "invitation_id": invitation.id,
                    "team_id": team_id,
                    "invitee_user_id": invitee_user_id,
                },
            )
            return invitation

    async def attach_dm_message(
        self, invitation_id: int, dm_channel_id: int, dm_message_id: int
    ) -> None:
        async with self._db.transaction() as session:
            inv = await InvitationRepository(session).get_by_id(invitation_id)
            if inv is not None:
                inv.dm_channel_id = dm_channel_id
                inv.dm_message_id = dm_message_id

    async def validate_for_acceptance(
        self, invitation_id: int, invitee_user_id: int, *, now: datetime | None = None
    ) -> TeamInvitation:

        current_now = ensure_utc(now) if now else datetime.now(UTC)
        async with self._db.session() as session:
            inv_repo = InvitationRepository(session)
            team_repo = TeamRepository(session)
            t_repo = TournamentRepository(session)

            inv = await inv_repo.get_with_team(invitation_id)
            if inv is None:
                raise NotFoundError("Приглашение не найдено.")
            if inv.invitee_user_id != invitee_user_id:
                raise PermissionDeniedError("Это приглашение предназначено другому пользователю.")
            if inv.status != InvitationStatus.PENDING:
                raise ConflictError(f"Приглашение больше не активно (статус: {inv.status.value}).")
            if ensure_utc(inv.expires_at) <= current_now:
                raise ConflictError("Срок действия приглашения истёк.")

            tournament = await t_repo.get_with_settings(inv.tournament_id)
            if tournament is None or tournament.status != TournamentStatus.REGISTRATION_OPEN:
                raise ValidationError("Регистрация на турнир уже закрыта.")

            total_cap = inv.team.max_members + (tournament.substitutes_count or 0)
            if len(inv.team.members) >= total_cap:
                raise CapacityExceededError("Команда уже полностью укомплектована.")

            if await team_repo.get_member_in_tournament(inv.tournament_id, invitee_user_id):
                raise ConflictError("Вы уже состоите в команде этого турнира.")
            return inv

    async def accept_invitation(
        self,
        *,
        invitation_id: int,
        invitee_user_id: int,
        invitee_username: str,
        full_name: str,
        age: int | str,
        game_nick: str,
        timezone_str: str,
        profile_url: str,
        rank_mmr: str,
        now: datetime | None = None,
    ) -> tuple[TeamInvitation, Team]:

        current_now = ensure_utc(now) if now else datetime.now(UTC)

        clean_name = validate_non_empty(full_name, "Имя", max_length=128)
        clean_age = validate_age(age)
        clean_nick = validate_non_empty(game_nick, "Игровой ник", max_length=128)
        clean_tz = validate_timezone_str(timezone_str)
        clean_url = validate_url(profile_url, "Ссылка на игровой профиль", optional=False)
        assert clean_url is not None
        clean_rank = validate_non_empty(rank_mmr, "Ранг / MMR / ELO", max_length=128)

        async with self._db.session() as pre_session:
            pre_inv = await InvitationRepository(pre_session).get_by_id(invitation_id)
            if pre_inv is None:
                raise NotFoundError("Приглашение не найдено.")
            lock_team_id = pre_inv.team_id

        async with self._get_team_lock(lock_team_id), self._db.transaction() as session:
            inv_repo = InvitationRepository(session)
            team_repo = TeamRepository(session)
            r_repo = RegistrationRepository(session)
            t_repo = TournamentRepository(session)
            audit = AuditLogRepository(session)
            sync_repo = SpreadsheetSyncRepository(session)

            inv = await inv_repo.get_with_team(invitation_id)
            if inv is None:
                raise NotFoundError("Приглашение не найдено.")
            if inv.invitee_user_id != invitee_user_id:
                raise PermissionDeniedError("Это приглашение предназначено другому пользователю.")
            if inv.status != InvitationStatus.PENDING:
                raise ConflictError("Это приглашение уже обработано или отменено.")
            if ensure_utc(inv.expires_at) <= current_now:
                inv.status = InvitationStatus.EXPIRED
                raise ConflictError("Срок действия приглашения истёк.")

            tournament = await t_repo.get_with_settings(inv.tournament_id)
            if tournament is None or tournament.status != TournamentStatus.REGISTRATION_OPEN:
                raise ValidationError("Регистрация на турнир уже закрыта.")

            team = await team_repo.get_full(inv.team_id)
            if team is None:
                raise NotFoundError("Команда больше не существует.")
            total_capacity = team.max_members + (tournament.substitutes_count or 0)
            if len(team.members) >= total_capacity:
                raise CapacityExceededError("В команде уже максимальное количество участников (включая запасных).")

            if await team_repo.get_member_in_tournament(inv.tournament_id, invitee_user_id):
                raise ConflictError("Вы уже состоите в команде этого турнира.")
            if await r_repo.get_active_by_user(inv.tournament_id, invitee_user_id):
                raise ConflictError("Вы уже зарегистрированы на этот турнир.")

            inv.status = InvitationStatus.ACCEPTED
            inv.responded_at = current_now

            is_sub = len(team.members) >= team.max_members
            member = TeamMember(
                team_id=team.id,
                tournament_id=inv.tournament_id,
                user_id=invitee_user_id,
                username=invitee_username,
                is_captain=False,
                is_substitute=is_sub,
                full_name=clean_name,
                age=clean_age,
                game_nick=clean_nick,
                timezone=clean_tz,
                profile_url=clean_url,
                rank_mmr=clean_rank,
            )
            await team_repo.add_member(member)
            await session.refresh(team, ["members"])

            await audit.log(
                guild_id=tournament.guild_id,
                tournament_id=inv.tournament_id,
                actor_user_id=invitee_user_id,
                action="invitation.accepted",
                new_value={
                    "invitation_id": inv.id,
                    "team_id": team.id,
                    "user_id": invitee_user_id,
                    "game_nick": clean_nick,
                },
            )
            await sync_repo.add(
                SpreadsheetSyncTask(
                    tournament_id=inv.tournament_id,
                    task_type=SyncTaskType.FULL_SYNC,
                )
            )
            updated_team = await team_repo.get_full(team.id)
            assert updated_team is not None
            return inv, updated_team

    async def decline_invitation(
        self, invitation_id: int, invitee_user_id: int, *, now: datetime | None = None
    ) -> TeamInvitation:
        current_now = ensure_utc(now) if now else datetime.now(UTC)
        async with self._db.transaction() as session:
            inv_repo = InvitationRepository(session)
            t_repo = TournamentRepository(session)
            audit = AuditLogRepository(session)

            inv = await inv_repo.get_with_team(invitation_id)
            if inv is None:
                raise NotFoundError("Приглашение не найдено.")
            if inv.invitee_user_id != invitee_user_id:
                raise PermissionDeniedError("Это приглашение предназначено другому пользователю.")
            if inv.status != InvitationStatus.PENDING:
                raise ConflictError("Это приглашение уже обработано.")

            inv.status = InvitationStatus.DECLINED
            inv.responded_at = current_now

            tournament = await t_repo.get_with_settings(inv.tournament_id)
            await audit.log(
                guild_id=tournament.guild_id if tournament else None,
                tournament_id=inv.tournament_id,
                actor_user_id=invitee_user_id,
                action="invitation.declined",
                new_value={"invitation_id": inv.id, "team_id": inv.team_id},
            )
            return inv

    async def cancel_invitation(self, invitation_id: int, actor_user_id: int) -> TeamInvitation:
        async with self._db.transaction() as session:
            inv_repo = InvitationRepository(session)
            t_repo = TournamentRepository(session)
            audit = AuditLogRepository(session)

            inv = await inv_repo.get_with_team(invitation_id)
            if inv is None:
                raise NotFoundError("Приглашение не найдено.")
            if inv.team.captain_user_id != actor_user_id:
                raise PermissionDeniedError("Только капитан может отменять приглашения.")
            if inv.status != InvitationStatus.PENDING:
                raise ConflictError("Можно отменить только ожидающее приглашение.")

            inv.status = InvitationStatus.CANCELLED
            inv.responded_at = datetime.now(UTC)

            tournament = await t_repo.get_with_settings(inv.tournament_id)
            await audit.log(
                guild_id=tournament.guild_id if tournament else None,
                tournament_id=inv.tournament_id,
                actor_user_id=actor_user_id,
                action="invitation.cancelled",
                new_value={"invitation_id": inv.id, "team_id": inv.team_id},
            )
            return inv

    async def expire_due_invitations(self, now: datetime | None = None) -> int:
        current_now = ensure_utc(now) if now else datetime.now(UTC)
        async with self._db.transaction() as session:
            inv_repo = InvitationRepository(session)
            due = await inv_repo.list_expired_pending(current_now)
            for inv in due:
                inv.status = InvitationStatus.EXPIRED
            return len(due)

    async def list_pending_for_team(self, team_id: int) -> list[TeamInvitation]:
        async with self._db.session() as session:
            return await InvitationRepository(session).list_pending_for_team(team_id)
