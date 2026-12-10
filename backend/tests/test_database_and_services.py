from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from core.constants import (
    BracketType,
    InvitationStatus,
    MatchFormat,
    RegistrationStatus,
    TournamentStatus,
    TournamentType,
)
from core.dependencies import ServiceContainer
from core.exceptions import (
    CapacityExceededError,
    ConflictError,
    InvalidStateTransitionError,
    PermissionDeniedError,
    ValidationError,
)
from database.repositories.system_repo import AuditLogRepository


async def _create_sample_tournament(
    services: ServiceContainer,
    guild_id: int,
    guild_name: str,
    *,
    name: str = "Winter Cup",
    t_type: TournamentType = TournamentType.SOLO,
    team_size: int = 1,
    bracket_type: BracketType = BracketType.SINGLE_ELIMINATION,
):
    return await services.tournaments.create_tournament(
        guild_id=guild_id,
        guild_name=guild_name,
        author_id=100,
        author_name="admin",
        name=name,
        description="Official tournament description",
        rules="Be respectful. No cheats.",
        prize_pool="1000 USD",
        tournament_type=t_type,
        team_size=team_size,
        match_format=MatchFormat.BO3,
        bracket_type=bracket_type,
    )


@pytest.mark.asyncio
async def test_tournament_crud_pagination_and_state_machine(
    services: ServiceContainer, sample_guild: tuple[int, str]
) -> None:
    gid, gname = sample_guild
    t1 = await _create_sample_tournament(services, gid, gname, name="Cup 1")
    t2 = await _create_sample_tournament(services, gid, gname, name="Cup 2")
    t3 = await _create_sample_tournament(services, gid, gname, name="Cup 3")


    page1, total = await services.tournaments.list_tournaments(gid, page=1, page_size=2)
    assert total == 3
    assert [t.id for t, _ in page1] == [t3.id, t2.id]

    page2, _ = await services.tournaments.list_tournaments(gid, page=2, page_size=2)
    assert [t.id for t, _ in page2] == [t1.id]


    with pytest.raises(InvalidStateTransitionError):
        await services.tournaments.transition_status(t1.id, TournamentStatus.COMPLETED, 100)


    t1 = await services.tournaments.transition_status(
        t1.id, TournamentStatus.REGISTRATION_OPEN, 100
    )
    assert t1.status == TournamentStatus.REGISTRATION_OPEN
    t1 = await services.tournaments.transition_status(
        t1.id, TournamentStatus.REGISTRATION_CLOSED, 100
    )
    t1 = await services.tournaments.transition_status(t1.id, TournamentStatus.CANCELLED, 100)
    assert t1.status == TournamentStatus.CANCELLED


    updated = await services.tournaments.update_tournament(t2.id, 100, name="Cup 2 Updated")
    assert updated.name == "Cup 2 Updated"

    deleted_name = await services.tournaments.delete_tournament(t3.id, 100)
    assert deleted_name == "Cup 3"


@pytest.mark.asyncio
async def test_solo_registration_duplicate_capacity_and_review(
    services: ServiceContainer, sample_guild: tuple[int, str]
) -> None:
    gid, gname = sample_guild
    t = await _create_sample_tournament(services, gid, gname, t_type=TournamentType.SOLO)
    await services.tournaments.update_tournament(t.id, 100, max_registrations=2)
    await services.tournaments.transition_status(t.id, TournamentStatus.REGISTRATION_OPEN, 100)

    reg1 = await services.registrations.register_solo(
        tournament_id=t.id,
        user_id=201,
        username="player1",
        full_name="Alex",
        age=20,
        game_nick="AlexPro",
        timezone_str="UTC+3",
        profile_url="https://tracker.gg/alex",
        rank_mmr="2400 ELO",
        agreed_to_rules=True,
    )
    assert reg1.status == RegistrationStatus.PENDING


    with pytest.raises(ConflictError):
        await services.registrations.register_solo(
            tournament_id=t.id,
            user_id=201,
            username="player1",
            full_name="Alex",
            age=20,
            game_nick="AlexPro",
            timezone_str="UTC+3",
            profile_url="https://tracker.gg/alex",
            rank_mmr="2400 ELO",
            agreed_to_rules=True,
        )


    await services.registrations.register_solo(
        tournament_id=t.id,
        user_id=202,
        username="player2",
        full_name="Bob",
        age=22,
        game_nick="BobGG",
        timezone_str="UTC",
        profile_url="https://tracker.gg/bob",
        rank_mmr="2100 ELO",
        agreed_to_rules=True,
    )

    with pytest.raises(CapacityExceededError):
        await services.registrations.register_solo(
            tournament_id=t.id,
            user_id=203,
            username="player3",
            full_name="Chris",
            age=19,
            game_nick="ChrisX",
            timezone_str="UTC",
            profile_url="https://tracker.gg/chris",
            rank_mmr="2000 ELO",
            agreed_to_rules=True,
        )


    accepted = await services.registrations.review_registration(
        reg1.id, RegistrationStatus.ACCEPTED, 100
    )
    assert accepted.status == RegistrationStatus.ACCEPTED

    edited = await services.registrations.edit_registration(reg1.id, 100, game_nick="AlexRenamed")
    assert edited.game_nick == "AlexRenamed"

    async with services.db.session() as session:
        logs = await AuditLogRepository(session).list_by_tournament(t.id)
        assert any(log.action == "registration.edited" for log in logs)


@pytest.mark.asyncio
async def test_group_team_invitations_and_concurrent_accept(
    services: ServiceContainer, sample_guild: tuple[int, str]
) -> None:
    gid, gname = sample_guild
    t = await _create_sample_tournament(
        services, gid, gname, t_type=TournamentType.GROUP, team_size=2
    )
    await services.tournaments.transition_status(t.id, TournamentStatus.REGISTRATION_OPEN, 100)

    team = await services.teams.create_team_with_captain(
        tournament_id=t.id,
        captain_user_id=301,
        captain_username="cap1",
        team_name="Alpha Squad",
        full_name="Ivan",
        age=21,
        game_nick="CapIvan",
        timezone_str="UTC+3",
        profile_url="https://tracker.gg/ivan",
        rank_mmr="3000 ELO",
        agreed_to_rules=True,
    )
    assert len(team.members) == 1
    assert team.members[0].is_captain is True


    with pytest.raises(ValidationError):
        await services.invitations.create_invitation(
            team_id=team.id,
            inviter_user_id=301,
            invitee_user_id=301,
            invitee_username="cap1",
        )


    with pytest.raises(PermissionDeniedError):
        await services.invitations.create_invitation(
            team_id=team.id,
            inviter_user_id=302,
            invitee_user_id=303,
            invitee_username="p3",
        )

    inv1 = await services.invitations.create_invitation(
        team_id=team.id,
        inviter_user_id=301,
        invitee_user_id=302,
        invitee_username="member2",
    )
    inv2 = await services.invitations.create_invitation(
        team_id=team.id,
        inviter_user_id=301,
        invitee_user_id=303,
        invitee_username="member3",
    )


    results = await asyncio.gather(
        services.invitations.accept_invitation(
            invitation_id=inv1.id,
            invitee_user_id=302,
            invitee_username="member2",
            full_name="Max",
            age=19,
            game_nick="MaxPlay",
            timezone_str="UTC+3",
            profile_url="https://tracker.gg/max",
            rank_mmr="2500 ELO",
        ),
        services.invitations.accept_invitation(
            invitation_id=inv2.id,
            invitee_user_id=303,
            invitee_username="member3",
            full_name="Leo",
            age=20,
            game_nick="LeoPlay",
            timezone_str="UTC+3",
            profile_url="https://tracker.gg/leo",
            rank_mmr="2600 ELO",
        ),
        return_exceptions=True,
    )
    successes = [r for r in results if not isinstance(r, Exception)]
    failures = [r for r in results if isinstance(r, Exception)]
    assert len(successes) == 1
    assert len(failures) == 1


    declined = await services.invitations.decline_invitation(
        inv2.id if isinstance(results[1], Exception) else inv1.id,
        303 if isinstance(results[1], Exception) else 302,
    )
    assert declined.status == InvitationStatus.DECLINED


    updated_team, disbanded = await services.teams.leave_team(team.id, 301)
    assert disbanded is False
    assert updated_team is not None
    assert len(updated_team.members) == 1
    assert updated_team.members[0].is_captain is True


    future = datetime.now(UTC) + timedelta(hours=48)
    expired_count = await services.invitations.expire_due_invitations(now=future)
    assert expired_count == 0
