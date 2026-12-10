from __future__ import annotations

from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from core.constants import RegistrationStatus, TournamentStatus
from database.models.participant import Registration
from database.models.tournament import Tournament, TournamentSettings
from database.repositories.base import BaseRepository


class TournamentRepository(BaseRepository[Tournament]):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, Tournament)

    async def get_with_settings(self, tournament_id: int) -> Tournament | None:
        stmt = (
            select(Tournament)
            .where(Tournament.id == tournament_id)
            .options(selectinload(Tournament.settings))
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_public_code(self, public_code: str) -> Tournament | None:
        stmt = (
            select(Tournament)
            .where(Tournament.public_code == public_code)
            .options(selectinload(Tournament.settings))
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_by_guild(
        self,
        guild_id: int,
        *,
        page: int = 1,
        page_size: int = 5,
    ) -> tuple[list[Tournament], int]:

        count_stmt = (
            select(func.count()).select_from(Tournament).where(Tournament.guild_id == guild_id)
        )
        total = int((await self.session.execute(count_stmt)).scalar_one())

        offset = max(0, (page - 1) * page_size)
        stmt = (
            select(Tournament)
            .where(Tournament.guild_id == guild_id)
            .options(selectinload(Tournament.settings))
            .order_by(desc(Tournament.created_at), desc(Tournament.id))
            .limit(page_size)
            .offset(offset)
        )
        items = list((await self.session.execute(stmt)).scalars().all())
        return items, total

    async def count_active_registrations(self, tournament_id: int) -> int:
        stmt = (
            select(func.count())
            .select_from(Registration)
            .where(
                Registration.tournament_id == tournament_id,
                Registration.status.in_([RegistrationStatus.PENDING, RegistrationStatus.ACCEPTED]),
            )
        )
        return int((await self.session.execute(stmt)).scalar_one())

    async def list_published_active(self) -> list[Tournament]:
        stmt = select(Tournament).where(
            Tournament.published_message_id.is_not(None),
            Tournament.status.notin_([TournamentStatus.COMPLETED, TournamentStatus.CANCELLED]),
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def add_settings(self, settings: TournamentSettings) -> TournamentSettings:
        self.session.add(settings)
        await self.session.flush()
        return settings
