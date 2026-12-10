from __future__ import annotations

import pytest

from api.auth import SessionUser, create_session_token, decode_session_token
from core.config import get_settings
from core.crypto import validate_service_account_json
from core.exceptions import ValidationError
from core.time_parser import parse_timezone
from integrations.google_sheets.formatter import _safe_cell


def test_session_cookie_encrypts_oauth_access_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("API_SESSION_SECRET", "super-strong-test-secret-0123456789abcdef")
    get_settings.cache_clear()
    try:
        secret_token = "discord-oauth-bearer-secret-xyz"
        user = SessionUser(
            user_id=123456789012345678,
            username="admin_user",
            global_name="Admin",
            avatar_url="https://cdn.discordapp.com/embed/avatars/0.png",
            access_token=secret_token,
        )
        cookie_val = create_session_token(user)

        assert secret_token not in cookie_val
        decoded = decode_session_token(cookie_val)
        assert decoded is not None
        assert decoded.user_id == user.user_id
        assert decoded.access_token == secret_token


        assert decode_session_token(cookie_val[:-2] + "AA") is None
    finally:
        get_settings.cache_clear()


def test_google_sheets_formula_injection_neutralized() -> None:
    assert _safe_cell("=IMPORTXML(\"https://evil.test\", \"//a\")") == "'=IMPORTXML(\"https://evil.test\", \"//a\")"
    assert _safe_cell("+1+1") == "'+1+1"
    assert _safe_cell("-2+3") == "'-2+3"
    assert _safe_cell("@SUM(A1:A2)") == "'@SUM(A1:A2)"
    assert _safe_cell("—") == "—"
    assert _safe_cell("NormalNick") == "NormalNick"


@pytest.mark.parametrize("bad_tz", ["UTC+333", "UTC+99", "UTC+15", "UTC-13", "UTC+3:17", "UTC3"])
def test_invalid_utc_offsets_rejected(bad_tz: str) -> None:
    with pytest.raises(ValidationError):
        parse_timezone(bad_tz)


@pytest.mark.parametrize("good_tz", ["UTC", "UTC+3", "UTC-5", "UTC+5:30", "UTC+14", "Europe/Moscow"])
def test_valid_timezones_accepted(good_tz: str) -> None:
    assert parse_timezone(good_tz) is not None


def test_validate_service_account_json() -> None:
    valid = (
        '{"type":"service_account","client_email":"sa@proj.iam.gserviceaccount.com",'
        '"private_key":"-----BEGIN PRIVATE KEY-----\\nabc\\n-----END PRIVATE KEY-----\\n"}'
    )
    compact, email = validate_service_account_json(valid)
    assert email == "sa@proj.iam.gserviceaccount.com"
    assert "service_account" in compact

    with pytest.raises(ValidationError):
        validate_service_account_json('{"type":"authorized_user"}')
