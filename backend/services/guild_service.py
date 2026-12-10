from __future__ import annotations

import json
from typing import Any

from core.constants import MAX_PAGE_SIZE, MIN_PAGE_SIZE
from core.crypto import decrypt_secret, encrypt_secret, validate_service_account_json
from core.exceptions import PermissionDeniedError, ValidationError
from core.validators import extract_spreadsheet_id, validate_timezone_str
from database.models.guild import Guild, GuildSettings
from database.repositories.guild_repo import GuildRepository
from database.repositories.system_repo import AuditLogRepository
from database.session import DatabaseManager


class GuildService:


    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    async def ensure_guild(self, guild_id: int, guild_name: str) -> Guild:
        async with self._db.transaction() as session:
            repo = GuildRepository(session)
            return await repo.get_or_create(guild_id, guild_name)

    async def get_settings(
        self, guild_id: int, guild_name: str = "Discord Server"
    ) -> GuildSettings:
        async with self._db.transaction() as session:
            repo = GuildRepository(session)
            guild = await repo.get_or_create(guild_id, guild_name)
            return guild.settings

    async def get_guild_google_sa(self, guild_id: int) -> tuple[dict[str, Any] | None, str | None]:

        async with self._db.session() as session:
            gs = await GuildRepository(session).get_settings(guild_id)
            if gs is None or not gs.google_service_account_json_enc:
                return None, None
            raw = decrypt_secret(gs.google_service_account_json_enc)
            return json.loads(raw), gs.google_service_account_email

    async def update_settings(
        self,
        guild_id: int,
        actor_user_id: int,
        *,
        guild_name: str = "Discord Server",
        tournaments_per_page: int | None = None,
        default_timezone: str | None = None,
        log_channel_id: int | None = None,
        clear_log_channel: bool = False,
        google_spreadsheet_id: str | None = None,
        google_service_account_json: str | None = None,
        clear_google_service_account: bool = False,
        notifications_enabled: bool | None = None,
        invitations_enabled: bool | None = None,
        invitation_expire_hours: int | None = None,
        allow_team_leave: bool | None = None,
        auto_sync_sheets: bool | None = None,
        time_display_format: str | None = None,
    ) -> GuildSettings:
        async with self._db.transaction() as session:
            repo = GuildRepository(session)
            audit = AuditLogRepository(session)
            guild = await repo.get_or_create(guild_id, guild_name)
            gs = guild.settings

            old_snapshot: dict[str, Any] = {}
            new_snapshot: dict[str, Any] = {}

            if tournaments_per_page is not None:
                if not (MIN_PAGE_SIZE <= tournaments_per_page <= MAX_PAGE_SIZE):
                    raise ValidationError(
                        f"Количество турниров на странице должно быть от {MIN_PAGE_SIZE} до {MAX_PAGE_SIZE}."
                    )
                old_snapshot["tournaments_per_page"] = gs.tournaments_per_page
                gs.tournaments_per_page = tournaments_per_page
                new_snapshot["tournaments_per_page"] = tournaments_per_page

            if default_timezone is not None:
                tz = validate_timezone_str(default_timezone)
                old_snapshot["default_timezone"] = gs.default_timezone
                gs.default_timezone = tz
                new_snapshot["default_timezone"] = tz

            if clear_log_channel:
                old_snapshot["log_channel_id"] = gs.log_channel_id
                gs.log_channel_id = None
                new_snapshot["log_channel_id"] = None
            elif log_channel_id is not None:
                old_snapshot["log_channel_id"] = gs.log_channel_id
                gs.log_channel_id = log_channel_id
                new_snapshot["log_channel_id"] = log_channel_id

            if google_spreadsheet_id is not None:
                cleaned = google_spreadsheet_id.strip()
                resolved_sid = extract_spreadsheet_id(cleaned) if cleaned else None
                old_snapshot["google_spreadsheet_id"] = gs.google_spreadsheet_id
                gs.google_spreadsheet_id = resolved_sid
                new_snapshot["google_spreadsheet_id"] = resolved_sid

            if clear_google_service_account:
                old_snapshot["google_service_account_email"] = gs.google_service_account_email
                gs.google_service_account_email = None
                gs.google_service_account_json_enc = None
                new_snapshot["google_service_account_email"] = None
            elif google_service_account_json is not None and google_service_account_json.strip():
                compact_json, client_email = validate_service_account_json(
                    google_service_account_json
                )
                old_snapshot["google_service_account_email"] = gs.google_service_account_email
                gs.google_service_account_email = client_email
                gs.google_service_account_json_enc = encrypt_secret(compact_json)
                new_snapshot["google_service_account_email"] = client_email

            if notifications_enabled is not None:
                old_snapshot["notifications_enabled"] = gs.notifications_enabled
                gs.notifications_enabled = notifications_enabled
                new_snapshot["notifications_enabled"] = notifications_enabled

            if invitations_enabled is not None:
                old_snapshot["invitations_enabled"] = gs.invitations_enabled
                gs.invitations_enabled = invitations_enabled
                new_snapshot["invitations_enabled"] = invitations_enabled

            if invitation_expire_hours is not None:
                if not (1 <= invitation_expire_hours <= 168):
                    raise ValidationError(
                        "Срок действия приглашения должен быть от 1 до 168 часов."
                    )
                old_snapshot["invitation_expire_hours"] = gs.invitation_expire_hours
                gs.invitation_expire_hours = invitation_expire_hours
                new_snapshot["invitation_expire_hours"] = invitation_expire_hours

            if allow_team_leave is not None:
                old_snapshot["allow_team_leave"] = gs.allow_team_leave
                gs.allow_team_leave = allow_team_leave
                new_snapshot["allow_team_leave"] = allow_team_leave

            if auto_sync_sheets is not None:
                old_snapshot["auto_sync_sheets"] = gs.auto_sync_sheets
                gs.auto_sync_sheets = auto_sync_sheets
                new_snapshot["auto_sync_sheets"] = auto_sync_sheets

            if time_display_format is not None:
                if time_display_format not in {"F", "f", "D", "d", "t", "T", "R"}:
                    raise ValidationError(
                        "Некорректный формат времени Discord (F, f, D, d, t, T, R)."
                    )
                old_snapshot["time_display_format"] = gs.time_display_format
                gs.time_display_format = time_display_format
                new_snapshot["time_display_format"] = time_display_format

            if new_snapshot:
                await audit.log(
                    guild_id=guild_id,
                    actor_user_id=actor_user_id,
                    action="guild.settings_updated",
                    old_value=old_snapshot,
                    new_value=new_snapshot,
                )

            return gs

    async def update_access_policy(
        self,
        guild_id: int,
        actor_user_id: int,
        *,
        is_guild_owner: bool,
        guild_name: str = "Discord Server",
        access_mode: str,
        allowed_user_ids: list[int] | None = None,
    ) -> GuildSettings:

        if not is_guild_owner:
            raise PermissionDeniedError(
                "Только владелец сервера Discord может изменять права доступа к боту."
            )
        if access_mode not in {"admins", "owner_only", "custom_users"}:
            raise ValidationError(
                "Некорректный режим доступа. Допустимо: admins, owner_only, custom_users."
            )

        clean_ids: list[int] | None = None
        if allowed_user_ids is not None:
            clean_ids = sorted({int(uid) for uid in allowed_user_ids if int(uid) > 0})

        async with self._db.transaction() as session:
            repo = GuildRepository(session)
            audit = AuditLogRepository(session)
            guild = await repo.get_or_create(guild_id, guild_name)
            gs = guild.settings
            old_val = {"access_mode": gs.access_mode, "allowed_user_ids": gs.allowed_user_ids}
            gs.access_mode = access_mode
            gs.allowed_user_ids = clean_ids if access_mode == "custom_users" else gs.allowed_user_ids
            await audit.log(
                guild_id=guild_id,
                actor_user_id=actor_user_id,
                action="guild.access_policy_updated",
                old_value=old_val,
                new_value={"access_mode": gs.access_mode, "allowed_user_ids": gs.allowed_user_ids},
            )
            return gs

    async def check_user_access(
        self,
        guild_id: int,
        user_id: int,
        *,
        is_guild_owner: bool,
        is_discord_admin: bool,
        bot_owner_id: int = 0,
    ) -> bool:

        if is_guild_owner or (bot_owner_id and user_id == bot_owner_id):
            return True
        async with self._db.session() as session:
            gs = await GuildRepository(session).get_settings(guild_id)
        mode = gs.access_mode if gs else "admins"
        if mode == "owner_only":
            return False
        if mode == "custom_users":
            allowed = {int(uid) for uid in (gs.allowed_user_ids or [])} if gs else set()
            return user_id in allowed

        return is_discord_admin
