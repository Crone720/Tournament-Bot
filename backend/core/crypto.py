from __future__ import annotations

import base64
import hashlib
import json

from cryptography.fernet import Fernet, InvalidToken

from core.config import get_settings
from core.exceptions import ValidationError

MAX_SA_JSON_BYTES = 64 * 1024


def _derive_fernet() -> Fernet:
    settings = get_settings()
    seed = settings.api_session_secret or settings.bot_token or "local-test-fallback-key-01234567"
    key = base64.urlsafe_b64encode(hashlib.sha256(seed.encode("utf-8")).digest())
    return Fernet(key)


def encrypt_secret(plaintext: str) -> str:
    return _derive_fernet().encrypt(plaintext.encode("utf-8")).decode("ascii")


def decrypt_secret(ciphertext: str) -> str:
    try:
        return _derive_fernet().decrypt(ciphertext.encode("ascii")).decode("utf-8")
    except InvalidToken as exc:
        raise ValidationError("Не удалось расшифровать сохранённый ключ сервера.") from exc


def validate_service_account_json(raw_json: str) -> tuple[str, str]:

    text = raw_json.strip()
    if not text:
        raise ValidationError("JSON-ключ Google Service Account не может быть пустым.")
    if len(text.encode("utf-8")) > MAX_SA_JSON_BYTES:
        raise ValidationError("Файл JSON слишком большой (максимум 64 КБ).")

    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValidationError("Некорректный JSON-файл ключа Google Service Account.") from exc

    if not isinstance(data, dict):
        raise ValidationError("JSON-ключ должен быть объектом.")

    if data.get("type") != "service_account":
        raise ValidationError("Неверный тип ключа: ожидается Google Service Account (`service_account`).")

    client_email = str(data.get("client_email", "")).strip()
    private_key = str(data.get("private_key", "")).strip()
    if not client_email or "@" not in client_email:
        raise ValidationError("В JSON-ключе отсутствует корректное поле `client_email`.")
    if "BEGIN PRIVATE KEY" not in private_key:
        raise ValidationError("В JSON-ключе отсутствует корректное поле `private_key`.")

    compact = json.dumps(data, separators=(",", ":"), ensure_ascii=False)
    return compact, client_email
