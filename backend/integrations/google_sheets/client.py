from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from pathlib import Path
from typing import Any

from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from core.constants import SHEET_APPLICATIONS, SHEET_BRACKET, SHEET_PARTICIPANTS
from core.exceptions import GoogleSheetsError
from database.models.bracket import Bracket
from database.models.participant import Registration, TournamentParticipant
from integrations.google_sheets.formatter import (
    build_applications_rows,
    build_bracket_grid,
    build_bracket_style_requests,
    build_participants_rows,
    build_table_style_requests,
)

logger = logging.getLogger(__name__)

SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]


class GoogleSheetsClient:


    def __init__(self, service_account_file: str, default_spreadsheet_id: str = "") -> None:
        self._sa_file = service_account_file
        self._default_spreadsheet_id = default_spreadsheet_id
        self._default_service: Any | None = None
        self._guild_services: dict[str, Any] = {}
        self._sa_email_cache: str | None = None

    @property
    def is_configured(self) -> bool:
        return bool(self._sa_file and Path(self._sa_file).is_file())

    @property
    def default_spreadsheet_id(self) -> str:
        return self._default_spreadsheet_id

    @property
    def service_account_email(self) -> str | None:

        if self._sa_email_cache is not None:
            return self._sa_email_cache
        if not self.is_configured:
            return None
        try:
            data = json.loads(Path(self._sa_file).read_text(encoding="utf-8"))
            email = str(data.get("client_email", "")).strip()
            self._sa_email_cache = email or None
        except Exception:
            return None
        return self._sa_email_cache

    def _get_service(self, sa_info: dict[str, Any] | None = None) -> Any:
        if sa_info is not None:
            key_hash = hashlib.sha256(
                json.dumps(sa_info, sort_keys=True).encode("utf-8")
            ).hexdigest()
            cached = self._guild_services.get(key_hash)
            if cached is not None:
                return cached
            creds = service_account.Credentials.from_service_account_info(sa_info, scopes=SCOPES)
            svc = build("sheets", "v4", credentials=creds, cache_discovery=False)
            self._guild_services[key_hash] = svc
            return svc

        if self._default_service is not None:
            return self._default_service
        if not self._sa_file:
            raise GoogleSheetsError("GOOGLE_SERVICE_ACCOUNT_FILE не указан в .env.")
        sa_path = Path(self._sa_file)
        if not sa_path.is_file():
            raise GoogleSheetsError(f"Файл Service Account не найден: {sa_path}")

        creds = service_account.Credentials.from_service_account_file(str(sa_path), scopes=SCOPES)
        self._default_service = build("sheets", "v4", credentials=creds, cache_discovery=False)
        return self._default_service

    def _resolve_spreadsheet_id(self, spreadsheet_id: str | None) -> str:
        sid = (spreadsheet_id or self._default_spreadsheet_id).strip()
        if not sid:
            raise GoogleSheetsError("GOOGLE_SPREADSHEET_ID не задан.")
        return sid

    async def check_connection(
        self,
        spreadsheet_id: str | None = None,
        *,
        sa_info: dict[str, Any] | None = None,
    ) -> dict[str, Any]:

        sid = self._resolve_spreadsheet_id(spreadsheet_id)

        def _call() -> dict[str, Any]:
            svc = self._get_service(sa_info)
            meta = svc.spreadsheets().get(spreadsheetId=sid).execute()
            return {
                "title": meta.get("properties", {}).get("title", ""),
                "sheets": [s["properties"]["title"] for s in meta.get("sheets", [])],
            }

        try:
            return await asyncio.to_thread(_call)
        except HttpError as exc:
            raise GoogleSheetsError(f"Ошибка Google Sheets API: {exc}") from exc
        except Exception as exc:
            raise GoogleSheetsError(f"Не удалось подключиться к Google Sheets: {exc}") from exc

    async def ensure_required_sheets(
        self,
        spreadsheet_id: str | None = None,
        *,
        sa_info: dict[str, Any] | None = None,
    ) -> dict[str, int]:

        sid = self._resolve_spreadsheet_id(spreadsheet_id)
        required = [SHEET_APPLICATIONS, SHEET_PARTICIPANTS, SHEET_BRACKET]

        def _call() -> dict[str, int]:
            svc = self._get_service(sa_info)
            meta = svc.spreadsheets().get(spreadsheetId=sid).execute()
            existing: dict[str, int] = {
                s["properties"]["title"]: int(s["properties"]["sheetId"])
                for s in meta.get("sheets", [])
            }
            add_requests = [
                {"addSheet": {"properties": {"title": title}}}
                for title in required
                if title not in existing
            ]
            if add_requests:
                resp = (
                    svc.spreadsheets()
                    .batchUpdate(spreadsheetId=sid, body={"requests": add_requests})
                    .execute()
                )
                for reply in resp.get("replies", []):
                    props = reply.get("addSheet", {}).get("properties", {})
                    if "title" in props and "sheetId" in props:
                        existing[props["title"]] = int(props["sheetId"])
            return existing

        try:
            return await asyncio.to_thread(_call)
        except HttpError as exc:
            raise GoogleSheetsError(f"Ошибка создания листов Google Sheets: {exc}") from exc

    async def _write_and_style(
        self,
        spreadsheet_id: str,
        sheet_title: str,
        values: list[list[Any]],
        style_requests: list[dict[str, Any]],
        *,
        sa_info: dict[str, Any] | None = None,
    ) -> None:
        def _call() -> None:
            svc = self._get_service(sa_info)
            svc.spreadsheets().values().clear(
                spreadsheetId=spreadsheet_id,
                range=f"'{sheet_title}'!A1:ZZ1000",
                body={},
            ).execute()
            if values:
                svc.spreadsheets().values().update(
                    spreadsheetId=spreadsheet_id,
                    range=f"'{sheet_title}'!A1",
                    valueInputOption="RAW",
                    body={"values": values},
                ).execute()
            if style_requests:
                svc.spreadsheets().batchUpdate(
                    spreadsheetId=spreadsheet_id,
                    body={"requests": style_requests},
                ).execute()

        try:
            await asyncio.to_thread(_call)
        except HttpError as exc:
            raise GoogleSheetsError(f"Ошибка записи на лист {sheet_title}: {exc}") from exc

    async def sync_applications(
        self,
        registrations: list[Registration],
        *,
        spreadsheet_id: str | None = None,
        sa_info: dict[str, Any] | None = None,
    ) -> None:
        sid = self._resolve_spreadsheet_id(spreadsheet_id)
        sheets = await self.ensure_required_sheets(sid, sa_info=sa_info)
        rows = build_applications_rows(registrations)
        reqs = build_table_style_requests(
            sheets[SHEET_APPLICATIONS],
            num_rows=len(rows),
            num_cols=len(rows[0]),
            status_col_index=len(rows[0]) - 1,
        )
        await self._write_and_style(sid, SHEET_APPLICATIONS, rows, reqs, sa_info=sa_info)

    async def sync_participants(
        self,
        participants: list[TournamentParticipant],
        *,
        spreadsheet_id: str | None = None,
        sa_info: dict[str, Any] | None = None,
    ) -> None:
        sid = self._resolve_spreadsheet_id(spreadsheet_id)
        sheets = await self.ensure_required_sheets(sid, sa_info=sa_info)
        rows = build_participants_rows(participants)
        reqs = build_table_style_requests(
            sheets[SHEET_PARTICIPANTS],
            num_rows=len(rows),
            num_cols=len(rows[0]),
            status_col_index=len(rows[0]) - 1,
        )
        await self._write_and_style(sid, SHEET_PARTICIPANTS, rows, reqs, sa_info=sa_info)

    async def sync_bracket(
        self,
        bracket: Bracket | None,
        participants: list[TournamentParticipant],
        *,
        spreadsheet_id: str | None = None,
        sa_info: dict[str, Any] | None = None,
    ) -> None:
        sid = self._resolve_spreadsheet_id(spreadsheet_id)
        sheets = await self.ensure_required_sheets(sid, sa_info=sa_info)
        grid, hints = build_bracket_grid(bracket, participants)
        num_cols = max((len(r) for r in grid), default=1)
        reqs = build_bracket_style_requests(
            sheets[SHEET_BRACKET],
            num_rows=len(grid),
            num_cols=num_cols,
            hints=hints,
        )
        await self._write_and_style(sid, SHEET_BRACKET, grid, reqs, sa_info=sa_info)
