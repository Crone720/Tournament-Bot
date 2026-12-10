from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import disnake
from core.exceptions import PermissionDeniedError


def is_guild_administrator(
    interaction: disnake.Interaction,
    *,
    owner_id: int = 0,
) -> bool:

    if owner_id and interaction.author.id == owner_id:
        return True
    if interaction.guild is None:
        return False
    member = interaction.author
    if isinstance(member, disnake.Member):
        return bool(member.guild_permissions.administrator)
    return False


def require_administrator(
    interaction: disnake.Interaction,
    *,
    owner_id: int = 0,
) -> None:

    if not is_guild_administrator(interaction, owner_id=owner_id):
        raise PermissionDeniedError(
            "Доступ запрещён. Для этого действия требуются права Администратора сервера."
        )


class InteractionGuard:


    def __init__(self) -> None:
        self._active: set[tuple[int, str]] = set()
        self._lock = asyncio.Lock()

    @asynccontextmanager
    async def acquire(self, user_id: int, action_key: str) -> AsyncIterator[bool]:
        key = (user_id, action_key)
        async with self._lock:
            if key in self._active:
                acquired = False
            else:
                self._active.add(key)
                acquired = True
        try:
            yield acquired
        finally:
            if acquired:
                async with self._lock:
                    self._active.discard(key)
