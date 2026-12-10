from __future__ import annotations

import base64
import hashlib
import json
import time
from dataclasses import dataclass

from cryptography.fernet import Fernet, InvalidToken
from fastapi import Cookie, HTTPException, status

from core.config import get_settings

SESSION_COOKIE_NAME = "tb_session"
OAUTH_STATE_COOKIE_NAME = "tb_oauth_state"
SESSION_COOKIE_PATH = "/"
SESSION_TTL_SECONDS = 7 * 24 * 3600


@dataclass(slots=True)
class SessionUser:
    user_id: int
    username: str
    global_name: str | None
    avatar_url: str
    access_token: str


def _get_fernet(secret: str) -> Fernet:
    if not secret or len(secret) < 16:
        raise RuntimeError("API_SESSION_SECRET must be configured with at least 16 characters.")
    key = base64.urlsafe_b64encode(hashlib.sha256(secret.encode("utf-8")).digest())
    return Fernet(key)


def create_session_token(user: SessionUser) -> str:

    settings = get_settings()
    fernet = _get_fernet(settings.api_session_secret)
    payload = {
        "uid": user.user_id,
        "u": user.username,
        "gn": user.global_name,
        "av": user.avatar_url,
        "at": user.access_token,
        "exp": int(time.time()) + SESSION_TTL_SECONDS,
    }
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    return fernet.encrypt(raw).decode("ascii")


def decode_session_token(token: str) -> SessionUser | None:
    if not token:
        return None
    try:
        settings = get_settings()
        fernet = _get_fernet(settings.api_session_secret)
        raw = fernet.decrypt(token.encode("ascii"), ttl=SESSION_TTL_SECONDS)
        data = json.loads(raw)
        if int(data.get("exp", 0)) < int(time.time()):
            return None
        return SessionUser(
            user_id=int(data["uid"]),
            username=str(data["u"]),
            global_name=data.get("gn"),
            avatar_url=str(data["av"]),
            access_token=str(data["at"]),
        )
    except (InvalidToken, Exception):
        return None


def require_session(
    tb_session: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> SessionUser:
    user = decode_session_token(tb_session or "")
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Требуется авторизация через Discord.",
        )
    return user
