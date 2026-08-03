import base64
import hashlib
import hmac
import json
import os
import secrets
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

LOCAL_KEY_PATH = Path(__file__).resolve().parents[1] / ".control_panel.key"


def _application_key() -> bytes:
    raw = os.getenv("TOKEN_ENCRYPTION_KEY") or os.getenv("APP_SECRET_KEY")
    if raw:
        try:
            decoded = base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4))
            if len(decoded) == 32:
                return decoded
        except Exception:
            pass
        if os.getenv("APP_ENV", "development").lower() == "production":
            raise RuntimeError("TOKEN_ENCRYPTION_KEY must be URL-safe base64 for exactly 32 bytes")
        return hashlib.sha256(raw.encode("utf-8")).digest()
    if os.getenv("APP_ENV", "development").lower() == "production":
        raise RuntimeError("Production requires TOKEN_ENCRYPTION_KEY")
    try:
        key = LOCAL_KEY_PATH.read_bytes()
        if len(key) == 32:
            return key
    except OSError:
        pass
    key = secrets.token_bytes(32)
    try:
        descriptor = os.open(LOCAL_KEY_PATH, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(key)
        return key
    except FileExistsError:
        existing = LOCAL_KEY_PATH.read_bytes()
        if len(existing) != 32:
            raise RuntimeError("Local token encryption key is invalid")
        return existing


class SecretBox:
    def __init__(self, key: bytes | None = None) -> None:
        self.key = key or _application_key()

    def encrypt(self, value: str, associated_data: str) -> str:
        nonce = secrets.token_bytes(12)
        ciphertext = AESGCM(self.key).encrypt(
            nonce,
            value.encode("utf-8"),
            associated_data.encode("utf-8"),
        )
        return base64.urlsafe_b64encode(nonce + ciphertext).decode("ascii")

    def decrypt(self, value: str, associated_data: str) -> str:
        payload = base64.urlsafe_b64decode(value.encode("ascii"))
        plaintext = AESGCM(self.key).decrypt(
            payload[:12],
            payload[12:],
            associated_data.encode("utf-8"),
        )
        return plaintext.decode("utf-8")


def new_token(size: int = 32) -> str:
    return secrets.token_urlsafe(size)


def digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def stable_identifier(value: str) -> str:
    key = _application_key()
    return hmac.new(key, value.strip().lower().encode("utf-8"), hashlib.sha256).hexdigest()


def masked_identifier(value: str) -> str:
    value = value.strip()
    if len(value) <= 4:
        return "••••"
    return f"{value[:2]}{'•' * max(2, len(value) - 4)}{value[-2:]}"


def safe_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
