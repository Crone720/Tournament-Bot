from __future__ import annotations

from types import SimpleNamespace

import disnake
import pytest
from disnake import ui
from core.constants import BracketType, MatchFormat, TournamentType
from core.dependencies import ServiceContainer
from core.exceptions import PermissionDeniedError
from bot.checks.permissions import InteractionGuard, require_administrator
from bot.components.builders import (
    build_admin_menu_container,
    build_public_tournament_container,
    build_wizard_container,
)
from bot.components.state import EphemeralStateStore
from bot.modals.forms import (
    build_open_registration_modal,
    build_registration_part1_modal,
    build_registration_part2_modal,
    build_wizard_step1_modal,
)


def test_server_side_admin_permission_check() -> None:
    non_admin = SimpleNamespace(
        author=SimpleNamespace(id=500, guild_permissions=SimpleNamespace(administrator=False)),
        guild=SimpleNamespace(id=1),
    )
    with pytest.raises(PermissionDeniedError):
        require_administrator(non_admin, owner_id=999)


    require_administrator(non_admin, owner_id=500)


    admin_member = disnake.Member.__new__(disnake.Member)
    assert admin_member is not None


@pytest.mark.asyncio
async def test_interaction_guard_prevents_double_click() -> None:
    guard = InteractionGuard()
    async with guard.acquire(123, "tb:wiz:save") as first:
        assert first is True
        async with guard.acquire(123, "tb:wiz:save") as second:
            assert second is False


def test_components_v2_builders_and_wizard_state() -> None:
    menu = build_admin_menu_container("Pro League")
    assert len(menu) == 1
    assert isinstance(menu[0], ui.Container)

    store = EphemeralStateStore(ttl_seconds=60)
    draft = store.get_wizard(1, 42)
    draft.name = "Masters"
    draft.description = "Season 1"
    draft.rules = "No exploits"
    draft.prize_pool = "$5000"
    draft.tournament_type = TournamentType.GROUP
    draft.team_size = 5
    draft.match_format = MatchFormat.BO3
    draft.bracket_type = BracketType.DOUBLE_ELIMINATION

    for step in (2, 3, 4, 5, 6):
        draft.step = step
        containers = build_wizard_container(draft)
        assert isinstance(containers[0], ui.Container)


@pytest.mark.asyncio
async def test_public_tournament_card_components_v2(
    services: ServiceContainer, sample_guild: tuple[int, str]
) -> None:
    gid, gname = sample_guild
    t = await services.tournaments.create_tournament(
        guild_id=gid,
        guild_name=gname,
        author_id=100,
        author_name="admin",
        name="Major",
        description="Official Major",
        rules="Rules text",
        prize_pool="$10000",
        tournament_type=TournamentType.SOLO,
        match_format=MatchFormat.BO5,
        bracket_type=BracketType.SINGLE_ELIMINATION,
        thumbnail_url="https://example.com/thumb.png",
        top_image_url="https://example.com/banner.png",
    )
    containers = build_public_tournament_container(t, reg_count=4)
    assert isinstance(containers[0], ui.Container)


def test_modals_respect_discord_5_component_limit() -> None:
    for modal in (
        build_wizard_step1_modal(),
        build_open_registration_modal(1),
        build_registration_part1_modal(custom_id="p1", title="Step 1", include_team_name=True),
        build_registration_part2_modal(custom_id="p2", title="Step 2", include_rules_checkbox=True),
    ):
        assert isinstance(modal, ui.Modal)
        assert 1 <= len(modal.components) <= 5
