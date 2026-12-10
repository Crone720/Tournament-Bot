from __future__ import annotations

import pytest
from core.constants import (
    BracketType,
    MatchFormat,
    RegistrationStatus,
    TournamentStatus,
    TournamentType,
)
from core.dependencies import ServiceContainer
from core.exceptions import PermissionDeniedError


@pytest.mark.asyncio
async def test_team_member_count_substitutes_tags_kick_and_avatar(
    services: ServiceContainer, sample_guild: tuple[int, str]
) -> None:
    gid, gname = sample_guild
    t = await services.tournaments.create_tournament(
        guild_id=gid,
        guild_name=gname,
        author_id=100,
        author_name="admin",
        name="Group Cup",
        description="5v5",
        rules="Fair play",
        prize_pool="5000 RUB",
        tournament_type=TournamentType.GROUP,
        team_size=2,
        substitutes_count=1,
        match_format=MatchFormat.BO3,
        bracket_type=BracketType.SINGLE_ELIMINATION,
    )
    assert t.substitutes_count == 1
    await services.tournaments.transition_status(t.id, TournamentStatus.REGISTRATION_OPEN, 100)

    team = await services.teams.create_team_with_captain(
        tournament_id=t.id,
        captain_user_id=201,
        captain_username="cap",
        team_name="MonsterKill",
        full_name="Ivan",
        age=20,
        game_nick="CapNick",
        timezone_str="UTC+3",
        profile_url="https://tracker.gg/cap",
        rank_mmr="8k",
        agreed_to_rules=True,
    )
    assert len(team.members) == 1
    regs = await services.registrations.list_registrations(t.id)
    reg = regs[0]


    inv1 = await services.invitations.create_invitation(
        team_id=team.id,
        inviter_user_id=201,
        invitee_user_id=202,
        invitee_username="player2",
    )
    _, team_after_1 = await services.invitations.accept_invitation(
        invitation_id=inv1.id,
        invitee_user_id=202,
        invitee_username="player2",
        full_name="Petr",
        age=19,
        game_nick="P2",
        timezone_str="UTC+3",
        profile_url="https://tracker.gg/p2",
        rank_mmr="5k",
    )
    assert len(team_after_1.members) == 2
    p2_member = next(m for m in team_after_1.members if m.user_id == 202)
    assert p2_member.is_substitute is False


    inv2 = await services.invitations.create_invitation(
        team_id=team.id,
        inviter_user_id=201,
        invitee_user_id=203,
        invitee_username="player3",
    )
    _, team_after_2 = await services.invitations.accept_invitation(
        invitation_id=inv2.id,
        invitee_user_id=203,
        invitee_username="player3",
        full_name="Alex",
        age=21,
        game_nick="Sub1",
        timezone_str="UTC+3",
        profile_url="https://tracker.gg/p3",
        rank_mmr="4k",
    )
    assert len(team_after_2.members) == 3
    sub_member = next(m for m in team_after_2.members if m.user_id == 203)
    assert sub_member.is_substitute is True


    tagged = await services.teams.set_member_role_tag(team.id, 201, 202, "Support 4")
    assert next(m for m in tagged.members if m.user_id == 202).role_tag == "Support 4"

    with_avatar = await services.teams.set_team_avatar(
        team.id, 201, "https://example.com/uploads/teams/logo.png"
    )
    assert with_avatar.avatar_url == "https://example.com/uploads/teams/logo.png"

    reviewed = await services.teams.review_team_member(
        team.id, p2_member.id, RegistrationStatus.ACCEPTED, 100
    )
    assert reviewed.member_status == RegistrationStatus.ACCEPTED


    after_kick, kicked_nick = await services.teams.kick_member(team.id, 201, 203)
    assert kicked_nick == "Sub1"
    assert len(after_kick.members) == 2


    reg_after_req, current_val, label = await services.registrations.request_field_fix(
        reg.id, "team_name", 100, reason="Use English letters"
    )
    assert current_val == "MonsterKill"
    assert label == "Название команды"
    assert reg_after_req.pending_fix_field == "team_name"

    reg_fixed = await services.registrations.apply_field_fix(reg.id, 201, "team_name", "NewSquad")
    assert reg_fixed.pending_fix_field is None
    assert reg_fixed.status == RegistrationStatus.PENDING
    refreshed_team = await services.teams.get_team(team.id)
    assert refreshed_team.name == "NewSquad"


@pytest.mark.asyncio
async def test_rejected_team_not_returned_and_can_reapply(
    services: ServiceContainer, sample_guild: tuple[int, str]
) -> None:
    gid, gname = sample_guild
    t = await services.tournaments.create_tournament(
        guild_id=gid,
        guild_name=gname,
        author_id=100,
        author_name="admin",
        name="Reapply Cup",
        description="desc",
        rules="rules",
        prize_pool="100",
        tournament_type=TournamentType.GROUP,
        team_size=2,
        match_format=MatchFormat.BO1,
        bracket_type=BracketType.SINGLE_ELIMINATION,
    )
    await services.tournaments.transition_status(t.id, TournamentStatus.REGISTRATION_OPEN, 100)

    await services.teams.create_team_with_captain(
        tournament_id=t.id,
        captain_user_id=301,
        captain_username="cap301",
        team_name="OldTeam",
        full_name="Ivan",
        age=20,
        game_nick="Cap301",
        timezone_str="UTC+3",
        profile_url="https://tracker.gg/301",
        rank_mmr="6k",
        agreed_to_rules=True,
    )
    reg = (await services.registrations.list_registrations(t.id))[0]
    await services.registrations.review_registration(reg.id, RegistrationStatus.REJECTED, 100)


    assert await services.teams.get_user_team(t.id, 301) is None


    team2 = await services.teams.create_team_with_captain(
        tournament_id=t.id,
        captain_user_id=301,
        captain_username="cap301",
        team_name="FreshTeam",
        full_name="Ivan",
        age=20,
        game_nick="Cap301",
        timezone_str="UTC+3",
        profile_url="https://tracker.gg/301",
        rank_mmr="6k",
        agreed_to_rules=True,
    )
    assert team2.name == "FreshTeam"
    assert await services.teams.get_user_team(t.id, 301) is not None


@pytest.mark.asyncio
async def test_owner_only_access_policy(
    services: ServiceContainer, sample_guild: tuple[int, str]
) -> None:
    gid, gname = sample_guild


    with pytest.raises(PermissionDeniedError):
        await services.guilds.update_access_policy(
            gid, 500, is_guild_owner=False, access_mode="owner_only"
        )


    assert await services.guilds.check_user_access(
        gid, 500, is_guild_owner=False, is_discord_admin=True
    )


    await services.guilds.update_access_policy(
        gid, 999, is_guild_owner=True, access_mode="owner_only", guild_name=gname
    )
    assert not await services.guilds.check_user_access(
        gid, 500, is_guild_owner=False, is_discord_admin=True
    )
    assert await services.guilds.check_user_access(
        gid, 999, is_guild_owner=True, is_discord_admin=True
    )


    await services.guilds.update_access_policy(
        gid,
        999,
        is_guild_owner=True,
        access_mode="custom_users",
        allowed_user_ids=[777],
        guild_name=gname,
    )
    assert await services.guilds.check_user_access(
        gid, 777, is_guild_owner=False, is_discord_admin=False
    )
    assert not await services.guilds.check_user_access(
        gid, 500, is_guild_owner=False, is_discord_admin=True
    )
    assert await services.guilds.check_user_access(
        gid, 999, is_guild_owner=True, is_discord_admin=False
    )
