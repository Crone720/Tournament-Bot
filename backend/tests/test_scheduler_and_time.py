from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from core.constants import (
    BracketType,
    MatchFormat,
    TournamentStatus,
    TournamentType,
)
from core.dependencies import ServiceContainer
from core.exceptions import ValidationError
from core.time_parser import parse_datetime_input, to_discord_timestamp


def test_parse_relative_durations() -> None:
    base = datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC)
    assert parse_datetime_input("12d 12h", now=base) == datetime(2026, 6, 14, 0, 0, 0, tzinfo=UTC)
    assert parse_datetime_input("1w 2d 5h", now=base) == datetime(2026, 6, 10, 17, 0, 0, tzinfo=UTC)
    assert parse_datetime_input("1month", now=base) == datetime(2026, 7, 1, 12, 0, 0, tzinfo=UTC)
    assert parse_datetime_input("30m 40s", now=base) == datetime(2026, 6, 1, 12, 30, 40, tzinfo=UTC)


def test_parse_absolute_dates_with_timezones() -> None:
    base = datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC)
    dt = parse_datetime_input("25.12 15:00 UTC+3", now=base)
    assert dt == datetime(2026, 12, 25, 12, 0, 0, tzinfo=UTC)

    dt_iana = parse_datetime_input("25.12.2026 15:00 Europe/Moscow", now=base)
    assert dt_iana == datetime(2026, 12, 25, 12, 0, 0, tzinfo=UTC)


def test_parse_discord_timestamp() -> None:
    dt = parse_datetime_input("<t:1798196400:F>")
    assert int(dt.timestamp()) == 1798196400
    assert to_discord_timestamp(dt, "R") == "<t:1798196400:R>"


def test_invalid_time_formats_raise() -> None:
    with pytest.raises(ValidationError):
        parse_datetime_input("not-a-date")
    with pytest.raises(ValidationError):
        parse_datetime_input("25.12 15:00 Mars/Olympus")


@pytest.mark.asyncio
async def test_scheduler_closes_registration_and_recovers_after_restart(
    services: ServiceContainer, sample_guild: tuple[int, str]
) -> None:
    gid, gname = sample_guild
    t = await services.tournaments.create_tournament(
        guild_id=gid,
        guild_name=gname,
        author_id=100,
        author_name="admin",
        name="Scheduled Cup",
        description="Desc",
        rules="Rules",
        prize_pool="100 USD",
        tournament_type=TournamentType.SOLO,
        match_format=MatchFormat.BO1,
        bracket_type=BracketType.SINGLE_ELIMINATION,
    )

    now = datetime(2026, 7, 1, 10, 0, 0, tzinfo=UTC)
    reg_end = now + timedelta(hours=2)
    start_at = now + timedelta(hours=4)


    with pytest.raises(ValidationError):
        await services.tournaments.open_registration(
            t.id,
            100,
            registration_end_at=start_at,
            start_at=reg_end,
            channel_id=123456789012345678,
            now=now,
        )

    await services.tournaments.open_registration(
        t.id,
        100,
        registration_end_at=reg_end,
        start_at=start_at,
        channel_id=123456789012345678,
        now=now,
    )

    closed_cb_called: list[int] = []
    started_cb_called: list[int] = []

    async def on_closed(tid: int) -> None:
        closed_cb_called.append(tid)

    async def on_started(tid: int) -> None:
        started_cb_called.append(tid)


    await services.scheduler.process_due_tasks(
        now=reg_end + timedelta(seconds=10),
        on_registration_closed=on_closed,
        on_tournament_started=on_started,
    )
    assert closed_cb_called == [t.id]
    assert started_cb_called == []
    assert (
        await services.tournaments.get_tournament(t.id)
    ).status == TournamentStatus.REGISTRATION_CLOSED


    await services.scheduler.process_due_tasks(
        now=start_at + timedelta(seconds=10),
        on_registration_closed=on_closed,
        on_tournament_started=on_started,
    )
    assert started_cb_called == [t.id]
    assert (await services.tournaments.get_tournament(t.id)).status == TournamentStatus.READY
