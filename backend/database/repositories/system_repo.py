from __future__ import annotations

from datetime import datetime

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from core.constants import (
    MatchStatus,
    ScheduledTaskStatus,
    ScheduledTaskType,
    SyncTaskStatus,
)
from database.models.bracket import (
    Bracket,
    BracketMatch,
    BracketRound,
    Match,
    MatchResult,
)
from database.models.system import AuditLog, ScheduledTask, SpreadsheetSyncTask
from database.repositories.base import BaseRepository


class BracketRepository(BaseRepository[Bracket]):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, Bracket)

    async def get_active_for_tournament(self, tournament_id: int) -> Bracket | None:
        stmt = (
            select(Bracket)
            .where(Bracket.tournament_id == tournament_id, Bracket.is_active.is_(True))
            .options(
                selectinload(Bracket.rounds)
                .selectinload(BracketRound.bracket_matches)
                .selectinload(BracketMatch.match)
                .selectinload(Match.participant1),
                selectinload(Bracket.rounds)
                .selectinload(BracketRound.bracket_matches)
                .selectinload(BracketMatch.match)
                .selectinload(Match.participant2),
                selectinload(Bracket.rounds)
                .selectinload(BracketRound.bracket_matches)
                .selectinload(BracketMatch.match)
                .selectinload(Match.winner),
            )
            .order_by(Bracket.id.desc())
        )
        return (await self.session.execute(stmt)).scalars().first()


class MatchRepository(BaseRepository[Match]):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, Match)

    async def get_full(self, match_id: int) -> Match | None:
        stmt = (
            select(Match)
            .where(Match.id == match_id)
            .options(
                selectinload(Match.participant1),
                selectinload(Match.participant2),
                selectinload(Match.winner),
                selectinload(Match.bracket_match),
                selectinload(Match.results),
            )
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list_by_tournament(
        self,
        tournament_id: int,
        *,
        status: MatchStatus | None = None,
    ) -> list[Match]:
        stmt = (
            select(Match)
            .where(Match.tournament_id == tournament_id)
            .options(
                selectinload(Match.participant1),
                selectinload(Match.participant2),
                selectinload(Match.winner),
                selectinload(Match.bracket_match),
            )
            .order_by(Match.section.asc(), Match.round_number.asc(), Match.match_number.asc())
        )
        if status is not None:
            stmt = stmt.where(Match.status == status)
        return list((await self.session.execute(stmt)).scalars().all())

    async def has_active_match(
        self, tournament_id: int, participant_id: int, *, exclude_match_id: int | None = None
    ) -> bool:
        stmt = select(Match.id).where(
            Match.tournament_id == tournament_id,
            Match.status == MatchStatus.IN_PROGRESS,
            or_(
                Match.participant1_id == participant_id,
                Match.participant2_id == participant_id,
            ),
        )
        if exclude_match_id is not None:
            stmt = stmt.where(Match.id != exclude_match_id)
        return (await self.session.execute(stmt)).first() is not None

    async def add_result(self, result_obj: MatchResult) -> MatchResult:
        self.session.add(result_obj)
        await self.session.flush()
        return result_obj


class AuditLogRepository(BaseRepository[AuditLog]):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, AuditLog)

    async def log(
        self,
        *,
        actor_user_id: int,
        action: str,
        guild_id: int | None = None,
        tournament_id: int | None = None,
        old_value: dict | None = None,
        new_value: dict | None = None,
    ) -> AuditLog:
        entry = AuditLog(
            guild_id=guild_id,
            tournament_id=tournament_id,
            actor_user_id=actor_user_id,
            action=action,
            old_value=old_value,
            new_value=new_value,
        )
        self.session.add(entry)
        await self.session.flush()
        return entry

    async def list_by_tournament(self, tournament_id: int, *, limit: int = 50) -> list[AuditLog]:
        stmt = (
            select(AuditLog)
            .where(AuditLog.tournament_id == tournament_id)
            .order_by(AuditLog.id.desc())
            .limit(limit)
        )
        return list((await self.session.execute(stmt)).scalars().all())


class ScheduledTaskRepository(BaseRepository[ScheduledTask]):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, ScheduledTask)

    async def list_due(self, now: datetime) -> list[ScheduledTask]:
        stmt = (
            select(ScheduledTask)
            .where(
                ScheduledTask.status == ScheduledTaskStatus.PENDING,
                ScheduledTask.run_at <= now,
            )
            .order_by(ScheduledTask.run_at.asc())
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def cancel_for_tournament(
        self,
        tournament_id: int,
        *,
        task_types: list[ScheduledTaskType] | None = None,
    ) -> int:
        stmt = select(ScheduledTask).where(
            ScheduledTask.tournament_id == tournament_id,
            ScheduledTask.status == ScheduledTaskStatus.PENDING,
        )
        if task_types:
            stmt = stmt.where(ScheduledTask.task_type.in_(task_types))
        tasks = list((await self.session.execute(stmt)).scalars().all())
        for task in tasks:
            task.status = ScheduledTaskStatus.CANCELLED
        await self.session.flush()
        return len(tasks)


class SpreadsheetSyncRepository(BaseRepository[SpreadsheetSyncTask]):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, SpreadsheetSyncTask)

    async def list_pending_due(
        self, now: datetime, *, limit: int = 20
    ) -> list[SpreadsheetSyncTask]:
        stmt = (
            select(SpreadsheetSyncTask)
            .where(
                SpreadsheetSyncTask.status.in_([SyncTaskStatus.PENDING, SyncTaskStatus.FAILED]),
                or_(
                    SpreadsheetSyncTask.next_retry_at.is_(None),
                    SpreadsheetSyncTask.next_retry_at <= now,
                ),
            )
            .order_by(SpreadsheetSyncTask.id.asc())
            .limit(limit)
        )
        return list((await self.session.execute(stmt)).scalars().all())
