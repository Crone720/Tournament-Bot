from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime

from core.constants import (
    ScheduledTaskStatus,
    ScheduledTaskType,
    TournamentStatus,
)
from core.time_parser import ensure_utc
from database.models.system import ScheduledTask
from database.repositories.system_repo import ScheduledTaskRepository
from database.session import DatabaseManager
from services.invitation_service import InvitationService
from services.tournament_service import TournamentService

logger = logging.getLogger(__name__)

TournamentCallback = Callable[[int], Awaitable[None]]


class ScheduleService:


    def __init__(
        self,
        db: DatabaseManager,
        tournament_service: TournamentService,
        invitation_service: InvitationService,
    ) -> None:
        self._db = db
        self._tournaments = tournament_service
        self._invitations = invitation_service

    async def schedule_task(
        self,
        *,
        tournament_id: int | None,
        task_type: ScheduledTaskType,
        run_at: datetime,
        payload: dict | None = None,
    ) -> ScheduledTask:
        async with self._db.transaction() as session:
            repo = ScheduledTaskRepository(session)
            task = ScheduledTask(
                tournament_id=tournament_id,
                task_type=task_type,
                run_at=ensure_utc(run_at),
                status=ScheduledTaskStatus.PENDING,
                payload=payload,
            )
            return await repo.add(task)

    async def process_due_tasks(
        self,
        *,
        now: datetime | None = None,
        on_registration_closed: TournamentCallback | None = None,
        on_tournament_started: TournamentCallback | None = None,
    ) -> int:

        current_now = ensure_utc(now) if now else datetime.now(UTC)

        async with self._db.session() as session:
            due_tasks = await ScheduledTaskRepository(session).list_due(current_now)

        processed = 0
        for task in due_tasks:
            await self._execute_single_task(
                task.id,
                current_now=current_now,
                on_registration_closed=on_registration_closed,
                on_tournament_started=on_tournament_started,
            )
            processed += 1


        await self._invitations.expire_due_invitations(now=current_now)
        return processed

    async def _execute_single_task(
        self,
        task_id: int,
        *,
        current_now: datetime,
        on_registration_closed: TournamentCallback | None,
        on_tournament_started: TournamentCallback | None,
    ) -> None:
        async with self._db.transaction() as session:
            repo = ScheduledTaskRepository(session)
            task = await repo.get_by_id(task_id)
            if task is None or task.status != ScheduledTaskStatus.PENDING:
                return
            task.status = ScheduledTaskStatus.RUNNING
            task.attempts += 1
            task_type = task.task_type
            tournament_id = task.tournament_id

        try:
            if task_type == ScheduledTaskType.CLOSE_REGISTRATION and tournament_id is not None:
                tournament = await self._tournaments.get_tournament(tournament_id)
                if tournament.status == TournamentStatus.REGISTRATION_OPEN:
                    await self._tournaments.transition_status(
                        tournament_id,
                        TournamentStatus.REGISTRATION_CLOSED,
                        actor_user_id=0,
                        reason="Автоматическое закрытие приёма заявок по расписанию",
                    )
                    if on_registration_closed is not None:
                        await on_registration_closed(tournament_id)

            elif task_type == ScheduledTaskType.START_TOURNAMENT and tournament_id is not None:
                tournament = await self._tournaments.get_tournament(tournament_id)
                if tournament.status in {
                    TournamentStatus.REGISTRATION_CLOSED,
                    TournamentStatus.READY,
                }:
                    if tournament.status == TournamentStatus.REGISTRATION_CLOSED:
                        await self._tournaments.transition_status(
                            tournament_id,
                            TournamentStatus.READY,
                            actor_user_id=0,
                            reason="Наступило время начала турнира",
                        )
                    if on_tournament_started is not None:
                        await on_tournament_started(tournament_id)

            elif task_type == ScheduledTaskType.EXPIRE_INVITATION:
                await self._invitations.expire_due_invitations(now=current_now)

            async with self._db.transaction() as session:
                task = await ScheduledTaskRepository(session).get_by_id(task_id)
                if task is not None:
                    task.status = ScheduledTaskStatus.COMPLETED
                    task.executed_at = current_now
                    task.last_error = None
        except Exception as exc:
            logger.exception("Scheduled task #%s (%s) failed: %s", task_id, task_type, exc)
            async with self._db.transaction() as session:
                task = await ScheduledTaskRepository(session).get_by_id(task_id)
                if task is not None:
                    task.status = ScheduledTaskStatus.FAILED
                    task.last_error = str(exc)[:1000]
