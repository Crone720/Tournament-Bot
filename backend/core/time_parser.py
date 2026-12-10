from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta, timezone, tzinfo
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from dateutil.relativedelta import relativedelta

from core.exceptions import ValidationError

_DISCORD_TS_RE = re.compile(r"^<t:(\d{9,12})(?::[tTdDfFR])?>$")
_RELATIVE_TOKEN_RE = re.compile(r"(\d+)\s*(months?|mon|mo|w|d|h|m|s)\b", re.IGNORECASE)
_UTC_OFFSET_RE = re.compile(r"^(?:UTC|GMT)\s*([+-])\s*(\d{1,2})(?::([0-5]\d))?$", re.IGNORECASE)
_ABS_DATE_RE = re.compile(r"^(\d{1,2})\.(\d{1,2})(?:\.(\d{4}))?\s+(\d{1,2}):(\d{2})(?:\s+(.+))?$")
_VALID_TZ_MINUTES = {0, 30, 45}


def parse_timezone(tz_str: str) -> tzinfo:

    raw = tz_str.strip()
    if not raw or raw.upper() in {"UTC", "GMT", "Z", "UTC+0", "UTC-0", "GMT+0", "GMT-0"}:
        return UTC

    offset_match = _UTC_OFFSET_RE.match(raw)
    if offset_match:
        sign = 1 if offset_match.group(1) == "+" else -1
        hours = int(offset_match.group(2))
        minutes = int(offset_match.group(3) or 0)
        if minutes not in _VALID_TZ_MINUTES:
            raise ValidationError(
                f"Некорректные минуты в часовом поясе «{raw}». Допустимы :00, :30, :45 (например UTC+5:30)."
            )
        total_minutes = sign * (hours * 60 + minutes)
        if total_minutes < -12 * 60 or total_minutes > 14 * 60:
            raise ValidationError(
                f"Некорректное смещение часового пояса «{raw}». Допустимый диапазон: от UTC-12 до UTC+14."
            )
        return timezone(timedelta(minutes=total_minutes))

    if raw.upper().startswith(("UTC", "GMT")):
        raise ValidationError(
            f"Некорректный формат часового пояса «{raw}». Используйте UTC+3, UTC-5, UTC+5:30 или Europe/Moscow."
        )

    try:
        return ZoneInfo(raw)
    except ZoneInfoNotFoundError as exc:
        raise ValidationError(
            f"Неизвестный часовой пояс: «{raw}». Используйте формат UTC+3 или Europe/Moscow."
        ) from exc


def parse_datetime_input(
    value: str,
    *,
    default_tz: str = "UTC",
    now: datetime | None = None,
) -> datetime:

    text = value.strip()
    if not text:
        raise ValidationError("Дата и время не могут быть пустыми.")

    base_now = (now or datetime.now(UTC)).astimezone(UTC)


    ts_match = _DISCORD_TS_RE.match(text)
    if ts_match:
        unix_ts = int(ts_match.group(1))
        try:
            return datetime.fromtimestamp(unix_ts, tz=UTC)
        except (OverflowError, OSError, ValueError) as exc:
            raise ValidationError("Некорректный Discord Timestamp.") from exc


    abs_match = _ABS_DATE_RE.match(text)
    if abs_match:
        day = int(abs_match.group(1))
        month = int(abs_match.group(2))
        year_str = abs_match.group(3)
        hour = int(abs_match.group(4))
        minute = int(abs_match.group(5))
        tz_part = abs_match.group(6) or default_tz
        tz = parse_timezone(tz_part)

        now_local = base_now.astimezone(tz)
        year = int(year_str) if year_str else now_local.year
        try:
            dt_local = datetime(year, month, day, hour, minute, tzinfo=tz)
        except ValueError as exc:
            raise ValidationError(f"Некорректная дата или время: {text}") from exc


        if not year_str and dt_local <= now_local:
            try:
                dt_local = dt_local.replace(year=year + 1)
            except ValueError as exc:
                raise ValidationError(f"Некорректная дата для следующего года: {text}") from exc

        return dt_local.astimezone(UTC)


    tokens = list(_RELATIVE_TOKEN_RE.finditer(text))
    if tokens:

        remainder = _RELATIVE_TOKEN_RE.sub("", text).strip()
        if remainder:
            raise ValidationError(
                f"Не удалось распознать фрагмент «{remainder}» в относительном времени «{text}»."
            )

        months = 0
        weeks = 0
        days = 0
        hours = 0
        minutes = 0
        seconds = 0

        for match in tokens:
            amount = int(match.group(1))
            unit = match.group(2).lower()
            if unit in {"month", "months", "mon", "mo"}:
                months += amount
            elif unit == "w":
                weeks += amount
            elif unit == "d":
                days += amount
            elif unit == "h":
                hours += amount
            elif unit == "m":
                minutes += amount
            elif unit == "s":
                seconds += amount

        delta = relativedelta(
            months=months,
            weeks=weeks,
            days=days,
            hours=hours,
            minutes=minutes,
            seconds=seconds,
        )
        result = base_now + delta
        if result <= base_now:
            raise ValidationError("Относительное время должно быть больше нуля.")
        return result.astimezone(UTC)

    raise ValidationError(
        "Неверный формат времени. Используйте:\n"
        "• Относительное: `2d 12h`, `1w 30m`, `1month`\n"
        "• Абсолютное: `25.12 15:00 UTC+3`\n"
        "• Discord Timestamp: `<t:1798196400:F>`"
    )


def ensure_utc(dt: datetime) -> datetime:

    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def to_discord_timestamp(dt: datetime, style: str = "F") -> str:

    unix_ts = int(ensure_utc(dt).timestamp())
    return f"<t:{unix_ts}:{style}>"


def format_time_pair(dt: datetime | None) -> str:

    if dt is None:
        return "Не указано"
    return f"{to_discord_timestamp(dt, 'F')} ({to_discord_timestamp(dt, 'R')})"
