from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from core.constants import InvitationStatus, RegistrationStatus
from database.models.participant import (
    Registration,
    Team,
    TeamInvitation,
    TeamMember,
    TournamentParticipant,
)
from database.repositories.base import BaseRepository


class RegistrationRepository(BaseRepository[Registration]):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, Registration)

    async def get_with_team(self, registration_id: int) -> Registration | None:
        stmt = (
            select(Registration)
            .where(Registration.id == registration_id)
            .options(
                selectinload(Registration.team).selectinload(Team.members),
                selectinload(Registration.participant),
            )
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def get_active_by_user(self, tournament_id: int, user_id: int) -> Registration | None:
        stmt = select(Registration).where(
            Registration.tournament_id == tournament_id,
            Registration.user_id == user_id,
            Registration.status.notin_([RegistrationStatus.WITHDRAWN, RegistrationStatus.REJECTED]),
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list_by_tournament(
        self,
        tournament_id: int,
        *,
        status: RegistrationStatus | None = None,
    ) -> list[Registration]:
        stmt = (
            select(Registration)
            .where(Registration.tournament_id == tournament_id)
            .options(
                selectinload(Registration.team).selectinload(Team.members),
                selectinload(Registration.participant),
            )
            .order_by(Registration.id.asc())
        )
        if status is not None:
            stmt = stmt.where(Registration.status == status)
        return list((await self.session.execute(stmt)).scalars().all())


class TeamRepository(BaseRepository[Team]):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, Team)

    async def get_full(self, team_id: int) -> Team | None:
        stmt = (
            select(Team)
            .where(Team.id == team_id)
            .options(
                selectinload(Team.members),
                selectinload(Team.invitations),
                selectinload(Team.registration),
            )
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def get_by_name(self, tournament_id: int, name: str) -> Team | None:
        stmt = select(Team).where(
            Team.tournament_id == tournament_id,
            func.lower(Team.name) == name.lower(),
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def get_member_in_tournament(self, tournament_id: int, user_id: int) -> TeamMember | None:
        stmt = select(TeamMember).where(
            TeamMember.tournament_id == tournament_id,
            TeamMember.user_id == user_id,
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def add_member(self, member: TeamMember) -> TeamMember:
        self.session.add(member)
        await self.session.flush()
        return member

    async def remove_member(self, member: TeamMember) -> None:
        await self.session.delete(member)
        await self.session.flush()

    async def list_by_tournament(self, tournament_id: int) -> list[Team]:
        stmt = (
            select(Team)
            .where(Team.tournament_id == tournament_id)
            .options(selectinload(Team.members), selectinload(Team.registration))
            .order_by(Team.id.asc())
        )
        return list((await self.session.execute(stmt)).scalars().all())


class InvitationRepository(BaseRepository[TeamInvitation]):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, TeamInvitation)

    async def get_with_team(self, invitation_id: int) -> TeamInvitation | None:
        stmt = (
            select(TeamInvitation)
            .where(TeamInvitation.id == invitation_id)
            .options(selectinload(TeamInvitation.team).selectinload(Team.members))
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def get_pending_for_user_in_team(
        self, team_id: int, invitee_user_id: int
    ) -> TeamInvitation | None:
        stmt = select(TeamInvitation).where(
            TeamInvitation.team_id == team_id,
            TeamInvitation.invitee_user_id == invitee_user_id,
            TeamInvitation.status == InvitationStatus.PENDING,
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list_pending_for_team(self, team_id: int) -> list[TeamInvitation]:
        stmt = (
            select(TeamInvitation)
            .where(
                TeamInvitation.team_id == team_id,
                TeamInvitation.status == InvitationStatus.PENDING,
            )
            .order_by(TeamInvitation.id.asc())
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def list_expired_pending(self, now: datetime) -> list[TeamInvitation]:
        stmt = select(TeamInvitation).where(
            TeamInvitation.status == InvitationStatus.PENDING,
            TeamInvitation.expires_at <= now,
        )
        return list((await self.session.execute(stmt)).scalars().all())


class ParticipantRepository(BaseRepository[TournamentParticipant]):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, TournamentParticipant)

    async def list_by_tournament(
        self,
        tournament_id: int,
        *,
        include_disqualified: bool = False,
    ) -> list[TournamentParticipant]:
        stmt = (
            select(TournamentParticipant)
            .where(TournamentParticipant.tournament_id == tournament_id)
            .options(
                selectinload(TournamentParticipant.registration),
                selectinload(TournamentParticipant.team).selectinload(Team.members),
            )
            .order_by(TournamentParticipant.seed.asc(), TournamentParticipant.id.asc())
        )
        if not include_disqualified:
            stmt = stmt.where(TournamentParticipant.is_disqualified.is_(False))
        return list((await self.session.execute(stmt)).scalars().all())

    async def get_by_registration(self, registration_id: int) -> TournamentParticipant | None:
        stmt = select(TournamentParticipant).where(
            TournamentParticipant.registration_id == registration_id
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()
