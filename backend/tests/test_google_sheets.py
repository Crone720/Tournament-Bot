from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import pytest
from core.constants import (
    BracketType,
    MatchFormat,
    RegistrationStatus,
    SyncTaskStatus,
    SyncTaskType,
    TournamentStatus,
    TournamentType,
)
from core.dependencies import ServiceContainer
from core.exceptions import GoogleSheetsError
from database.repositories.system_repo import SpreadsheetSyncRepository
from integrations.google_sheets.formatter import (
    build_applications_rows,
    build_bracket_grid,
    build_bracket_style_requests,
    build_participants_rows,
    build_table_style_requests,
    format_age_for_sheet,
)


def test_age_format_has_asterisk_for_sheets() -> None:
    assert format_age_for_sheet(20) == "20*"
    assert format_age_for_sheet(17) == "17*"


@pytest.mark.asyncio
async def test_google_sheets_rows_bracket_grid_and_outbox_retry(
    services: ServiceContainer, sample_guild: tuple[int, str]
) -> None:
    gid, gname = sample_guild
    t = await services.tournaments.create_tournament(
        guild_id=gid,
        guild_name=gname,
        author_id=100,
        author_name="admin",
        name="Sheets Cup",
        description="Desc",
        rules="Rules",
        prize_pool="$100",
        tournament_type=TournamentType.SOLO,
        match_format=MatchFormat.BO1,
        bracket_type=BracketType.SINGLE_ELIMINATION,
    )
    await services.tournaments.transition_status(t.id, TournamentStatus.REGISTRATION_OPEN, 100)

    for idx, age in enumerate((20, 24), start=1):
        reg = await services.registrations.register_solo(
            tournament_id=t.id,
            user_id=500 + idx,
            username=f"p{idx}",
            full_name=f"Name {idx}",
            age=age,
            game_nick=f"Nick{idx}",
            timezone_str="UTC",
            profile_url=f"https://tracker.gg/{idx}",
            rank_mmr=f"{2000 + idx * 100} ELO",
            agreed_to_rules=True,
        )
        await services.registrations.review_registration(reg.id, RegistrationStatus.ACCEPTED, 100)

    await services.tournaments.transition_status(t.id, TournamentStatus.REGISTRATION_CLOSED, 100)
    bracket = await services.brackets.generate_bracket(t.id, 100)
    matches = await services.brackets.list_matches(t.id)
    await services.brackets.report_result(matches[0].id, 100, 1, 0, confirm=True)

    regs = await services.registrations.list_registrations(t.id)
    app_rows = build_applications_rows(regs)
    assert app_rows[1][4] == "20*"
    assert app_rows[2][4] == "24*"

    async with services.db.session() as session:
        from database.repositories.participant_repo import ParticipantRepository

        participants = await ParticipantRepository(session).list_by_tournament(
            t.id, include_disqualified=True
        )

    part_rows = build_participants_rows(participants)
    assert len(part_rows) == 3
    assert {part_rows[1][6], part_rows[2][6]} == {"20*", "24*"}

    loaded_bracket = await services.brackets.get_active_bracket(t.id)
    grid, hints = build_bracket_grid(loaded_bracket, participants)
    assert len(grid) > 2
    assert any(h["type"] == "winner" for h in hints)

    table_reqs = build_table_style_requests(0, len(app_rows), len(app_rows[0]), status_col_index=13)
    bracket_reqs = build_bracket_style_requests(1, len(grid), 6, hints)
    assert len(table_reqs) >= 5
    assert len(bracket_reqs) >= 2


    mock_client = services.sheets_client
    mock_client._sa_file = "fake.json"

    type(mock_client).is_configured = property(lambda _self: True)
    mock_client.sync_applications = AsyncMock(side_effect=GoogleSheetsError("API 503"))
    mock_client.sync_participants = AsyncMock()
    mock_client.sync_bracket = AsyncMock()

    now = datetime(2026, 8, 1, 12, 0, 0, tzinfo=UTC)
    task = await services.spreadsheets.enqueue_sync(t.id, SyncTaskType.FULL_SYNC)
    await services.spreadsheets.process_pending_syncs(now=now)

    async with services.db.session() as session:
        stored = await SpreadsheetSyncRepository(session).get_by_id(task.id)
        assert stored is not None
        assert stored.status == SyncTaskStatus.FAILED
        assert stored.attempts == 1
        assert stored.next_retry_at is not None


    mock_client.sync_applications = AsyncMock(return_value=None)
    await services.spreadsheets.process_pending_syncs(now=now + timedelta(minutes=10))
    async with services.db.session() as session:
        stored2 = await SpreadsheetSyncRepository(session).get_by_id(task.id)
        assert stored2 is not None
        assert stored2.status == SyncTaskStatus.COMPLETED
    assert bracket is not None
