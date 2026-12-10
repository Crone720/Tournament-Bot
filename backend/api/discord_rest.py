from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

import aiohttp

from core.config import Settings
from core.constants import (
    BRACKET_TYPE_LABELS,
    MATCH_FORMAT_LABELS,
    STATUS_LABELS,
    TOURNAMENT_TYPE_LABELS,
    TournamentStatus,
    TournamentType,
)
from core.exceptions import ExternalServiceError
from core.time_parser import format_time_pair, to_discord_timestamp
from database.models.tournament import Tournament

logger = logging.getLogger(__name__)

DISCORD_API = "https://discord.com/api/v10"
IS_COMPONENTS_V2 = 1 << 15
ADMIN_BIT = 0x8


def default_discord_avatar(user_id: int) -> str:

    index = (user_id >> 22) % 6
    return f"https://cdn.discordapp.com/embed/avatars/{index}.png"


def build_avatar_url(user_id: int, avatar_hash: str | None, *, size: int = 64) -> str:
    if avatar_hash:
        ext = "gif" if avatar_hash.startswith("a_") else "png"
        return f"https://cdn.discordapp.com/avatars/{user_id}/{avatar_hash}.{ext}?size={size}"
    return default_discord_avatar(user_id)


def build_guild_icon_url(guild_id: int | str, icon_hash: str | None) -> str | None:
    if not icon_hash:
        return None
    ext = "gif" if icon_hash.startswith("a_") else "png"
    return f"https://cdn.discordapp.com/icons/{guild_id}/{icon_hash}.{ext}?size=128"


class DiscordRestClient:


    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._session: aiohttp.ClientSession | None = None
        self._bot_guilds_cache: tuple[float, dict[int, dict[str, Any]]] = (0.0, {})
        self._user_guilds_cache: dict[str, tuple[float, list[dict[str, Any]]]] = {}
        self._user_guilds_locks: dict[str, asyncio.Lock] = {}
        self._user_cache: dict[int, tuple[float, dict[str, Any]]] = {}

    async def _http(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15))
        return self._session

    async def close(self) -> None:
        if self._session is not None and not self._session.closed:
            await self._session.close()

    def _bot_headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bot {self._settings.bot_token}",
            "Content-Type": "application/json",
        }


    async def exchange_code(self, code: str) -> dict[str, Any]:
        http = await self._http()
        data = {
            "client_id": self._settings.discord_client_id,
            "client_secret": self._settings.discord_client_secret,
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": self._settings.discord_redirect_uri,
        }
        async with http.post(
            f"{DISCORD_API}/oauth2/token",
            data=data,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        ) as resp:
            payload = await resp.json()
            if resp.status != 200:
                logger.warning("Discord OAuth token exchange failed (%s): %s", resp.status, payload)
                raise ExternalServiceError("Не удалось завершить авторизацию через Discord.")
            return payload

    async def get_oauth_user(self, access_token: str) -> dict[str, Any]:
        http = await self._http()
        async with http.get(
            f"{DISCORD_API}/users/@me",
            headers={"Authorization": f"Bearer {access_token}"},
        ) as resp:
            if resp.status != 200:
                raise ExternalServiceError("Не удалось получить профиль Discord.")
            return await resp.json()

    async def get_oauth_guilds(self, access_token: str) -> list[dict[str, Any]]:
        now = time.monotonic()
        cached = self._user_guilds_cache.get(access_token)
        if cached and now - cached[0] < 60.0:
            return cached[1]

        lock = self._user_guilds_locks.setdefault(access_token, asyncio.Lock())
        async with lock:
            now = time.monotonic()
            cached = self._user_guilds_cache.get(access_token)
            if cached and now - cached[0] < 60.0:
                return cached[1]

            http = await self._http()
            async with http.get(
                f"{DISCORD_API}/users/@me/guilds",
                headers={"Authorization": f"Bearer {access_token}"},
            ) as resp:
                if resp.status == 429 and cached:
                    return cached[1]
                if resp.status != 200:
                    logger.warning("Discord /users/@me/guilds returned HTTP %s", resp.status)
                    raise ExternalServiceError("Не удалось получить список серверов Discord.")
                guilds: list[dict[str, Any]] = await resp.json()
                self._user_guilds_cache[access_token] = (time.monotonic(), guilds)
                return guilds


    async def get_bot_guilds(self) -> dict[int, dict[str, Any]]:
        now = time.monotonic()
        cached_at, cached_map = self._bot_guilds_cache
        if now - cached_at < 30.0 and cached_map:
            return cached_map

        http = await self._http()
        async with http.get(
            f"{DISCORD_API}/users/@me/guilds?limit=200",
            headers=self._bot_headers(),
        ) as resp:
            if resp.status != 200:
                logger.warning("Failed to fetch bot guilds: HTTP %s", resp.status)
                return cached_map
            rows = await resp.json()
            result = {int(g["id"]): g for g in rows}
            self._bot_guilds_cache = (now, result)
            return result

    async def get_guild_text_channels(self, guild_id: int) -> list[dict[str, Any]]:
        http = await self._http()
        async with http.get(
            f"{DISCORD_API}/guilds/{guild_id}/channels",
            headers=self._bot_headers(),
        ) as resp:
            if resp.status != 200:
                raise ExternalServiceError("Не удалось получить список каналов сервера.")
            channels = await resp.json()

            text_channels = [
                {
                    "id": str(c["id"]),
                    "name": c["name"],
                    "position": int(c.get("position", 0)),
                    "type": int(c.get("type", 0)),
                }
                for c in channels
                if int(c.get("type", -1)) in {0, 5}
            ]
            text_channels.sort(key=lambda c: c["position"])
            return text_channels

    async def get_user_profile(
        self, user_id: int | None, fallback_username: str = ""
    ) -> dict[str, Any]:

        if not user_id:
            return {
                "user_id": None,
                "username": fallback_username or "unknown",
                "global_name": fallback_username or None,
                "avatar_url": default_discord_avatar(0),
            }

        now = time.monotonic()
        cached = self._user_cache.get(user_id)
        if cached and now - cached[0] < 600.0:
            return cached[1]

        profile = {
            "user_id": str(user_id),
            "username": fallback_username or f"user_{user_id}",
            "global_name": None,
            "avatar_url": default_discord_avatar(user_id),
        }

        if self._settings.bot_token and user_id < 900_000_000_000_000_000:
            try:
                http = await self._http()
                async with http.get(
                    f"{DISCORD_API}/users/{user_id}",
                    headers=self._bot_headers(),
                ) as resp:
                    if resp.status == 200:
                        u = await resp.json()
                        profile = {
                            "user_id": str(user_id),
                            "username": u.get("username") or fallback_username,
                            "global_name": u.get("global_name"),
                            "avatar_url": build_avatar_url(user_id, u.get("avatar")),
                        }
            except Exception as exc:
                logger.debug("Could not fetch Discord user %s: %s", user_id, exc)

        self._user_cache[user_id] = (now, profile)
        return profile

    @staticmethod
    def build_v2_public_payload(
        t: Tournament,
        *,
        reg_count: int,
        winners: list[tuple[int, str]] | None = None,
    ) -> dict[str, Any]:

        children: list[dict[str, Any]] = []

        if t.top_image_url:
            children.append(
                {"type": 12, "items": [{"media": {"url": t.top_image_url}}]}
            )

        title_block = f"# {t.name}\n{t.description}"
        if t.thumbnail_url:
            children.append(
                {
                    "type": 9,
                    "components": [{"type": 10, "content": title_block}],
                    "accessory": {"type": 11, "media": {"url": t.thumbnail_url}},
                }
            )
        else:
            children.append({"type": 10, "content": title_block})

        children.append({"type": 14, "divider": True, "spacing": 1})

        unit = "команд" if t.tournament_type == TournamentType.GROUP else "участников"
        subs_part = f" + {t.substitutes_count} зап." if t.substitutes_count > 0 else ""
        type_str = TOURNAMENT_TYPE_LABELS[t.tournament_type] + (
            f" ({t.team_size} игр.{subs_part})" if t.tournament_type == TournamentType.GROUP else ""
        )
        if t.status == TournamentStatus.REGISTRATION_CLOSED and t.registration_end_at:
            reg_line = f"Приём заявок завершился {to_discord_timestamp(t.registration_end_at, 'R')}"
        else:
            reg_line = f"Окончание регистрации: {format_time_pair(t.registration_end_at)}"

        prize_text = (t.prize_pool or "—").replace("\\n", "\n").strip()
        prize_block = (
            f"**Призовой фонд:**\n{prize_text}"
            if "\n" in prize_text
            else f"**Призовой фонд:** {prize_text}"
        )
        winners_cnt = t.settings.winners_count if t.settings else 1

        children.append(
            {
                "type": 10,
                "content": (
                    f"{prize_block}\n"
                    f"**Тип турнира:** {type_str}\n"
                    f"**Формат матчей:** {MATCH_FORMAT_LABELS[t.match_format]}\n"
                    f"**Тип сетки:** {BRACKET_TYPE_LABELS[t.bracket_type]}\n"
                    f"**Призовых мест:** {winners_cnt}\n"
                    f"**{reg_line}**\n"
                    f"**Начало турнира:** {format_time_pair(t.start_at)}\n"
                    f"**Статус:** {STATUS_LABELS[t.status]}"
                ),
            }
        )

        if winners:
            children.append({"type": 14, "divider": True, "spacing": 1})
            w_lines = "\n".join(f"**{place} место** — {label}" for place, label in winners)
            children.append({"type": 10, "content": f"### Победители\n{w_lines}"})

        if t.bottom_image_url:
            children.append(
                {"type": 12, "items": [{"media": {"url": t.bottom_image_url}}]}
            )

        children.append({"type": 14, "divider": True, "spacing": 1})
        join_disabled = t.status != TournamentStatus.REGISTRATION_OPEN
        children.append(
            {
                "type": 1,
                "components": [
                    {
                        "type": 2,
                        "style": 1,
                        "label": "Участвовать",
                        "custom_id": f"tb:pub:join:{t.id}",
                        "disabled": join_disabled,
                    },
                    {
                        "type": 2,
                        "style": 2,
                        "label": "Правила",
                        "custom_id": f"tb:pub:rules:{t.id}",
                    },
                    {
                        "type": 2,
                        "style": 2,
                        "label": "Сетка",
                        "custom_id": f"tb:pub:bracket:{t.id}",
                    },
                ],
            }
        )
        children.append({"type": 10, "content": f"-# Зарегистрировано ({unit}): {reg_count}"})

        return {
            "flags": IS_COMPONENTS_V2,
            "components": [
                {
                    "type": 17,
                    "accent_color": t.embed_color,
                    "components": children,
                }
            ],
        }

    async def publish_tournament_message(
        self,
        channel_id: int,
        t: Tournament,
        *,
        reg_count: int,
        winners: list[tuple[int, str]] | None = None,
    ) -> int:

        http = await self._http()
        payload = self.build_v2_public_payload(t, reg_count=reg_count, winners=winners)
        async with http.post(
            f"{DISCORD_API}/channels/{channel_id}/messages",
            headers=self._bot_headers(),
            json=payload,
        ) as resp:
            data = await resp.json()
            if resp.status not in (200, 201):
                logger.warning("Failed to publish tournament #%s: %s", t.id, data)
                raise ExternalServiceError(
                    f"Не удалось отправить сообщение в канал (Discord HTTP {resp.status})."
                )
            return int(data["id"])

    async def edit_tournament_message(
        self,
        t: Tournament,
        *,
        reg_count: int,
        winners: list[tuple[int, str]] | None = None,
    ) -> None:

        if not t.published_channel_id or not t.published_message_id:
            return
        try:
            http = await self._http()
            payload = self.build_v2_public_payload(t, reg_count=reg_count, winners=winners)
            async with http.patch(
                f"{DISCORD_API}/channels/{t.published_channel_id}/messages/{t.published_message_id}",
                headers=self._bot_headers(),
                json=payload,
            ) as resp:
                if resp.status != 200:
                    body = await resp.text()
                    logger.warning(
                        "Failed to edit Discord message %s: HTTP %s %s",
                        t.published_message_id,
                        resp.status,
                        body[:200],
                    )
        except Exception as exc:
            logger.debug("Error editing Discord message for tournament #%s: %s", t.id, exc)

    async def send_field_rejection_dm(
        self,
        user_id: int,
        *,
        tournament_name: str,
        guild_name: str,
        guild_id: int,
        reg_id: int,
        field_key: str,
        field_label: str,
        reason: str | None = None,
    ) -> bool:

        http = await self._http()
        try:
            async with http.post(
                f"{DISCORD_API}/users/@me/channels",
                headers=self._bot_headers(),
                json={"recipient_id": str(user_id)},
            ) as dm_resp:
                if dm_resp.status not in (200, 201):
                    logger.warning(
                        "Cannot open DM channel with user %s: HTTP %s", user_id, dm_resp.status
                    )
                    return False
                dm_data = await dm_resp.json()
                dm_channel_id = dm_data["id"]

            guild_link = f"[{guild_name}](https://discord.com/channels/{guild_id})"
            reason_line = f"\n**Комментарий организатора:** {reason}" if reason else ""
            payload = {
                "flags": IS_COMPONENTS_V2,
                "components": [
                    {
                        "type": 17,
                        "accent_color": 0xD97706,
                        "components": [
                            {"type": 10, "content": "## Требуется исправление заявки"},
                            {
                                "type": 10,
                                "content": (
                                    f"Организатор турнира **«{tournament_name}»** с сервера {guild_link} "
                                    f"отклонил пункт **«{field_label}»**.{reason_line}\n\n"
                                    "Измените пункт по кнопке ниже. После исправления заявка "
                                    "автоматически будет подана повторно."
                                ),
                            },
                            {"type": 14, "divider": True, "spacing": 1},
                            {
                                "type": 1,
                                "components": [
                                    {
                                        "type": 2,
                                        "style": 1,
                                        "label": "Исправить",
                                        "custom_id": f"tb:fix:open:{reg_id}:{field_key}",
                                    }
                                ],
                            },
                        ],
                    }
                ],
            }
            async with http.post(
                f"{DISCORD_API}/channels/{dm_channel_id}/messages",
                headers=self._bot_headers(),
                json=payload,
            ) as msg_resp:
                if msg_resp.status not in (200, 201):
                    body = await msg_resp.text()
                    logger.warning(
                        "Failed to send field-rejection DM to %s: HTTP %s %s",
                        user_id,
                        msg_resp.status,
                        body[:200],
                    )
                    return False
                return True
        except Exception as exc:
            logger.warning("Error sending field-rejection DM to %s: %s", user_id, exc)
            return False
