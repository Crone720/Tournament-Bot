from __future__ import annotations

import json
import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from core.constants import MAX_SYNC_RETRIES, SyncTaskStatus, SyncTaskType
from core.crypto import decrypt_secret
from core.exceptions import GoogleSheetsError
from core.time_parser import ensure_utc
from database.models.system import SpreadsheetSyncTask
from database.repositories.guild_repo import GuildRepository
from database.repositories.participant_repo import (
    ParticipantRepository,
    RegistrationRepository,
)
from database.repositories.system_repo import BracketRepository, SpreadsheetSyncRepository
from database.repositories.tournament_repo import TournamentRepository
from database.session import DatabaseManager
from integrations.google_sheets.client import GoogleSheetsClient

logger = logging.getLogger(__name__)


class SpreadsheetService:


    def __init__(self, db: DatabaseManager, client: GoogleSheetsClient) -> None:
        self._db = db
        self._client = client

    async def enqueue_sync(
        self,
        tournament_id: int,
        task_type: SyncTaskType = SyncTaskType.FULL_SYNC,
    ) -> SpreadsheetSyncTask:
        async with self._db.transaction() as session:
            repo = SpreadsheetSyncRepository(session)
            task = SpreadsheetSyncTask(
                tournament_id=tournament_id,
                task_type=task_type,
                status=SyncTaskStatus.PENDING,
            )
            return await repo.add(task)

    async def resolve_guild_sheets_context(
        self, guild_id: int
    ) -> tuple[dict[str, Any] | None, str | None]:

        async with self._db.session() as session:
            gs = await GuildRepository(session).get_settings(guild_id)
            if gs is not None and gs.google_service_account_json_enc:
                raw = decrypt_secret(gs.google_service_account_json_enc)
                return json.loads(raw), gs.google_service_account_email
        return None, self._client.service_account_email

    async def _resolve_target_config(
        self, tournament_id: int
    ) -> tuple[str | None, dict[str, Any] | None, bool]:

        async with self._db.session() as session:
            t_repo = TournamentRepository(session)
            g_repo = GuildRepository(session)
            tournament = await t_repo.get_with_settings(tournament_id)
            if tournament is None:
                return None, None, False
            guild_settings = await g_repo.get_settings(tournament.guild_id)
            auto_sync = guild_settings.auto_sync_sheets if guild_settings else True
            sid = (
                (tournament.settings.google_spreadsheet_id if tournament.settings else None)
                or (guild_settings.google_spreadsheet_id if guild_settings else None)
            )
            sa_info = None
            if guild_settings and guild_settings.google_service_account_json_enc:
                sa_info = json.loads(decrypt_secret(guild_settings.google_service_account_json_enc))
            return sid, sa_info, auto_sync

    async def sync_tournament(
        self,
        tournament_id: int,
        task_type: SyncTaskType = SyncTaskType.FULL_SYNC,
        *,
        spreadsheet_id_override: str | None = None,
    ) -> None:

        target_sid, sa_info, _ = await self._resolve_target_config(tournament_id)
        sid = spreadsheet_id_override or target_sid

        async with self._db.session() as session:
            registrations = await RegistrationRepository(session).list_by_tournament(tournament_id)
            participants = await ParticipantRepository(session).list_by_tournament(
                tournament_id, include_disqualified=True
            )
            bracket = await BracketRepository(session).get_active_for_tournament(tournament_id)

        if task_type in {SyncTaskType.FULL_SYNC, SyncTaskType.SYNC_APPLICATIONS}:
            await self._client.sync_applications(registrations, spreadsheet_id=sid, sa_info=sa_info)

        if task_type in {SyncTaskType.FULL_SYNC, SyncTaskType.SYNC_PARTICIPANTS}:
            await self._client.sync_participants(participants, spreadsheet_id=sid, sa_info=sa_info)

        if task_type in {SyncTaskType.FULL_SYNC, SyncTaskType.SYNC_BRACKET}:
            await self._client.sync_bracket(
                bracket, participants, spreadsheet_id=sid, sa_info=sa_info
            )

    async def process_pending_syncs(self, *, now: datetime | None = None) -> int:

        current_now = ensure_utc(now) if now else datetime.now(UTC)
        async with self._db.session() as session:
            tasks = await SpreadsheetSyncRepository(session).list_pending_due(current_now)

        processed = 0
        for task in tasks:
            if task.attempts >= MAX_SYNC_RETRIES:
                continue

            _, sa_info, auto_sync = await self._resolve_target_config(task.tournament_id)
            if not auto_sync:
                continue
            if sa_info is None and not self._client.is_configured:
                continue

            async with self._db.transaction() as session:
                t = await SpreadsheetSyncRepository(session).get_by_id(task.id)
                if t is None or t.status == SyncTaskStatus.COMPLETED:
                    continue
                t.status = SyncTaskStatus.PROCESSING
                t.attempts += 1

            try:
                await self.sync_tournament(task.tournament_id, task.task_type)
                async with self._db.transaction() as session:
                    t = await SpreadsheetSyncRepository(session).get_by_id(task.id)
                    if t is not None:
                        t.status = SyncTaskStatus.COMPLETED
                        t.completed_at = current_now
                        t.last_error = None
                processed += 1
            except (GoogleSheetsError, Exception) as exc:
                logger.warning(
                    "Google Sheets sync task #%s (tournament=%s) failed: %s",
                    task.id,
                    task.tournament_id,
                    exc,
                )
                async with self._db.transaction() as session:
                    t = await SpreadsheetSyncRepository(session).get_by_id(task.id)
                    if t is not None:
                        t.status = SyncTaskStatus.FAILED
                        t.last_error = str(exc)[:1000]
                        backoff_seconds = min(3600, (2**t.attempts) * 30)
                        t.next_retry_at = current_now + timedelta(seconds=backoff_seconds)
        return processed
