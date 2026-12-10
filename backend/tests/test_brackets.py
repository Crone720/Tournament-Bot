from __future__ import annotations

import pytest
from core.constants import (
    BracketSection,
    BracketType,
    MatchFormat,
    MatchStatus,
    RegistrationStatus,
    SeedingMode,
    TournamentStatus,
    TournamentType,
)
from core.dependencies import ServiceContainer
from core.exceptions import ConflictError


async def _setup_tournament_with_players(
    services: ServiceContainer,
    guild_id: int,
    guild_name: str,
    count: int,
    bracket_type: BracketType,
    *,
    seeding_mode: SeedingMode = SeedingMode.RATING,
) -> int:
    t = await services.tournaments.create_tournament(
        guild_id=guild_id,
        guild_name=guild_name,
        author_id=100,
        author_name="admin",
        name=f"Cup {bracket_type.value} {count}",
        description="Bracket test tournament",
        rules="Standard rules",
        prize_pool="500 USD",
        tournament_type=TournamentType.SOLO,
        match_format=MatchFormat.BO3,
        bracket_type=bracket_type,
    )
    await services.tournaments.update_tournament(t.id, 100, seeding_mode=seeding_mode)
    await services.tournaments.transition_status(t.id, TournamentStatus.REGISTRATION_OPEN, 100)

    for i in range(1, count + 1):
        reg = await services.registrations.register_solo(
            tournament_id=t.id,
            user_id=1000 + i,
            username=f"user{i}",
            full_name=f"Player {i}",
            age=18 + (i % 10),
            game_nick=f"P{i}",
            timezone_str="UTC",
            profile_url=f"https://tracker.gg/p{i}",
            rank_mmr=f"{1000 + i * 100} ELO",
            agreed_to_rules=True,
        )
        await services.registrations.review_registration(reg.id, RegistrationStatus.ACCEPTED, 100)

    await services.tournaments.transition_status(t.id, TournamentStatus.REGISTRATION_CLOSED, 100)
    return t.id


async def _play_all_ready_matches(
    services: ServiceContainer,
    tournament_id: int,
    *,
    favor_p2_in_grand_final_r1: bool = False,
) -> int:

    played = 0
    for _ in range(200):
        matches = await services.brackets.list_matches(tournament_id)
        ready = [
            m
            for m in matches
            if m.status == MatchStatus.SCHEDULED
            and m.participant1_id is not None
            and m.participant2_id is not None
        ]
        if not ready:
            break
        for m in ready:
            if (
                favor_p2_in_grand_final_r1
                and m.section == BracketSection.GRAND_FINAL
                and m.round_number == 1
            ):
                await services.brackets.report_result(m.id, 100, 1, 2, confirm=True)
            else:
                await services.brackets.report_result(m.id, 100, 2, 0, confirm=True)
            played += 1
    return played


@pytest.mark.asyncio
@pytest.mark.parametrize("count", [2, 3, 4, 5, 8, 16])
async def test_single_elimination_various_counts(
    services: ServiceContainer, sample_guild: tuple[int, str], count: int
) -> None:
    gid, gname = sample_guild
    tid = await _setup_tournament_with_players(
        services, gid, gname, count, BracketType.SINGLE_ELIMINATION
    )
    bracket = await services.brackets.generate_bracket(tid, 100, rng_seed=42)
    assert bracket.is_active is True

    played = await _play_all_ready_matches(services, tid)

    assert played == count - 1

    final_bracket = await services.brackets.get_active_bracket(tid)
    assert final_bracket is not None
    assert final_bracket.winner_participant_id is not None
    assert final_bracket.runner_up_participant_id is not None
    assert final_bracket.winner_participant_id != final_bracket.runner_up_participant_id

    t = await services.tournaments.get_tournament(tid)
    assert t.status == TournamentStatus.COMPLETED


@pytest.mark.asyncio
@pytest.mark.parametrize("count", [2, 4, 8])
async def test_double_elimination_and_bracket_reset(
    services: ServiceContainer, sample_guild: tuple[int, str], count: int
) -> None:
    gid, gname = sample_guild
    tid = await _setup_tournament_with_players(
        services, gid, gname, count, BracketType.DOUBLE_ELIMINATION
    )
    await services.brackets.generate_bracket(tid, 100, rng_seed=42)


    played = await _play_all_ready_matches(services, tid, favor_p2_in_grand_final_r1=True)

    assert played == 2 * count - 1

    final_bracket = await services.brackets.get_active_bracket(tid)
    assert final_bracket is not None
    assert final_bracket.winner_participant_id is not None

    gf_matches = [
        m
        for m in await services.brackets.list_matches(tid)
        if m.section == BracketSection.GRAND_FINAL
    ]
    assert len(gf_matches) == 2


@pytest.mark.asyncio
@pytest.mark.parametrize("count", [4, 6, 8])
async def test_group_plus_playoffs_full_flow(
    services: ServiceContainer, sample_guild: tuple[int, str], count: int
) -> None:
    gid, gname = sample_guild
    tid = await _setup_tournament_with_players(
        services, gid, gname, count, BracketType.GROUP_PLAYOFFS
    )
    await services.brackets.generate_bracket(tid, 100, rng_seed=42)


    initial_matches = await services.brackets.list_matches(tid)
    assert all(m.section == BracketSection.GROUP for m in initial_matches)

    await _play_all_ready_matches(services, tid)


    all_matches = await services.brackets.list_matches(tid)
    assert any(m.section == BracketSection.PLAYOFFS for m in all_matches)

    final_bracket = await services.brackets.get_active_bracket(tid)
    assert final_bracket is not None
    assert final_bracket.winner_participant_id is not None


@pytest.mark.asyncio
async def test_no_simultaneous_active_matches_for_same_participant(
    services: ServiceContainer, sample_guild: tuple[int, str]
) -> None:
    gid, gname = sample_guild
    tid = await _setup_tournament_with_players(services, gid, gname, 4, BracketType.GROUP_PLAYOFFS)
    await services.brackets.generate_bracket(tid, 100)
    matches = await services.brackets.list_matches(tid)


    tid2 = await _setup_tournament_with_players(services, gid, gname, 6, BracketType.GROUP_PLAYOFFS)
    await services.brackets.generate_bracket(tid2, 100)
    g_matches = await services.brackets.list_matches(tid2)

    first = g_matches[0]
    overlapping = next(
        m for m in g_matches[1:] if first.participant1_id in (m.participant1_id, m.participant2_id)
    )
    await services.brackets.start_match(first.id, 100)
    with pytest.raises(ConflictError):
        await services.brackets.start_match(overlapping.id, 100)
    assert len(matches) >= 2
