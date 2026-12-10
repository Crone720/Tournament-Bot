from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from database.models.guild import Guild, GuildSettings
from database.repositories.base import BaseRepository


class GuildRepository(BaseRepository[Guild]):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, Guild)

    async def get_or_create(self, guild_id: int, guild_name: str) -> Guild:
        stmt = select(Guild).where(Guild.id == guild_id).options(selectinload(Guild.settings))
        result = await self.session.execute(stmt)
        guild = result.scalar_one_or_none()
        if guild is not None:
            if guild.name != guild_name:
                guild.name = guild_name
            if guild.settings is None:
                settings = GuildSettings(guild_id=guild_id)
                self.session.add(settings)
                await self.session.flush()
                guild.settings = settings
            return guild

        guild = Guild(id=guild_id, name=guild_name)
        self.session.add(guild)
        await self.session.flush()
        settings = GuildSettings(guild_id=guild_id)
        self.session.add(settings)
        await self.session.flush()
        guild.settings = settings
        return guild

    async def get_settings(self, guild_id: int) -> GuildSettings | None:
        stmt = select(GuildSettings).where(GuildSettings.guild_id == guild_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
