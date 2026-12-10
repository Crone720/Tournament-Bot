from __future__ import annotations

import re
from urllib.parse import urlparse

from core.constants import MAX_AGE, MAX_TEAM_SIZE, MIN_AGE, MIN_TEAM_SIZE
from core.exceptions import ValidationError
from core.time_parser import parse_timezone

_HEX_COLOR_RE = re.compile(r"^(?:#|0x)?([0-9a-fA-F]{6})$")
_IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".gif", ".webp")
_GSHEET_URL_RE = re.compile(r"/spreadsheets/d/([a-zA-Z0-9-_]{15,100})")
_GSHEET_ID_RE = re.compile(r"^[a-zA-Z0-9-_]{15,100}$")


def extract_spreadsheet_id(value: str) -> str:

    cleaned = value.strip()
    if not cleaned:
        raise ValidationError("Укажите ссылку на Google Таблицу или её ID.")

    url_match = _GSHEET_URL_RE.search(cleaned)
    if url_match:
        return url_match.group(1)

    if _GSHEET_ID_RE.match(cleaned):
        return cleaned

    raise ValidationError(
        "Не удалось распознать ссылку на Google Таблицу. "
        "Вставьте полную ссылку вида `https://docs.google.com/spreadsheets/d/.../edit`."
    )


def validate_non_empty(value: str, field_name: str, *, max_length: int = 255) -> str:

    cleaned = value.strip()
    if not cleaned:
        raise ValidationError(f"Поле «{field_name}» не может быть пустым.")
    if len(cleaned) > max_length:
        raise ValidationError(
            f"Поле «{field_name}» превышает максимальную длину ({max_length} симв.)."
        )
    return cleaned


def validate_url(
    value: str,
    field_name: str,
    *,
    optional: bool = False,
    require_image_hint: bool = False,
) -> str | None:

    cleaned = value.strip()
    if not cleaned:
        if optional:
            return None
        raise ValidationError(f"Поле «{field_name}» обязательно для заполнения.")

    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValidationError(
            f"Поле «{field_name}» должно содержать корректную ссылку http:// или https://."
        )

    if len(cleaned) > 1000:
        raise ValidationError(f"Ссылка в поле «{field_name}» слишком длинная.")

    if require_image_hint:
        path_lower = parsed.path.lower()

        has_ext = any(path_lower.endswith(ext) for ext in _IMAGE_EXTENSIONS)
        is_known_cdn = any(
            host in parsed.netloc.lower()
            for host in (
                "cdn.discordapp.com",
                "media.discordapp.net",
                "i.imgur.com",
                "images.unsplash.com",
                "raw.githubusercontent.com",
            )
        )
        if not (has_ext or is_known_cdn):
            raise ValidationError(
                f"Ссылка в поле «{field_name}» должна вести на изображение (.png, .jpg, .webp, .gif)."
            )

    return cleaned


def validate_hex_color(value: str, *, optional: bool = True) -> int | None:

    cleaned = value.strip()
    if not cleaned:
        if optional:
            return None
        raise ValidationError("Укажите цвет в формате HEX, например `#2F3136`.")

    match = _HEX_COLOR_RE.match(cleaned)
    if not match:
        raise ValidationError("Некорректный цвет. Используйте формат HEX, например `#3B82F6`.")
    return int(match.group(1), 16)


def validate_age(value: str | int) -> int:

    try:
        age = int(str(value).strip())
    except ValueError as exc:
        raise ValidationError("Возраст должен быть целым числом.") from exc

    if not (MIN_AGE <= age <= MAX_AGE):
        raise ValidationError(f"Возраст должен быть в диапазоне от {MIN_AGE} до {MAX_AGE}.")
    return age


def validate_team_size(value: str | int) -> int:

    try:
        size = int(str(value).strip())
    except ValueError as exc:
        raise ValidationError("Количество игроков в команде должно быть целым числом.") from exc

    if not (MIN_TEAM_SIZE <= size <= MAX_TEAM_SIZE):
        raise ValidationError(
            f"Количество игроков в команде должно быть от {MIN_TEAM_SIZE} до {MAX_TEAM_SIZE}."
        )
    return size


def validate_timezone_str(value: str) -> str:

    cleaned = value.strip()
    if not cleaned:
        raise ValidationError("Укажите часовой пояс, например `UTC+3` или `Europe/Moscow`.")
    parse_timezone(cleaned)
    return cleaned


def validate_channel_id(value: str | int) -> int:

    raw = str(value).strip()
    if raw.startswith("<#") and raw.endswith(">"):
        raw = raw[2:-1]
    if not raw.isdigit() or len(raw) < 17 or len(raw) > 22:
        raise ValidationError("Укажите корректный Discord ID канала (число из 17–20 цифр).")
    return int(raw)


def parse_rating_number(rank_mmr: str | None) -> float:

    if not rank_mmr:
        return 0.0
    match = re.search(r"(\d+(?:\.\d+)?)", rank_mmr.replace(",", ""))
    if not match:
        return 0.0
    try:
        return float(match.group(1))
    except ValueError:
        return 0.0
