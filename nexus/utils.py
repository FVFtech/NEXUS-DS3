from __future__ import annotations

from dataclasses import asdict, is_dataclass
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_EVEN
import hashlib
import hmac
import json
from typing import Any

SENSITIVE_KEYS = {"password", "passwd", "secret", "client_secret", "session_token", "token", "api_key", "private_key", "signature", "session_signing_key"}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def canonical_json(data: Any) -> str:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def sha256_json(data: Any) -> str:
    return hashlib.sha256(canonical_json(data).encode("utf-8")).hexdigest()


def money_to_minor(amount: Decimal | str | int, scale: int = 2) -> int:
    q = Decimal("1").scaleb(-scale)
    d = Decimal(str(amount)).quantize(q, rounding=ROUND_HALF_EVEN)
    return int(d.scaleb(scale))


def minor_to_money(minor: int, scale: int = 2) -> str:
    return str((Decimal(minor) / (Decimal(10) ** scale)).quantize(Decimal("1").scaleb(-scale)))


def to_jsonable(value: Any) -> Any:
    if is_dataclass(value):
        return {k: to_jsonable(v) for k, v in asdict(value).items()}
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, dict):
        return {str(k): to_jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [to_jsonable(v) for v in value]
    return value


def sign_payload(payload: str, key: str) -> str:
    return hmac.new(key.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()


def verify_signature(payload: str, signature: str, key: str) -> bool:
    expected = sign_payload(payload, key)
    return hmac.compare_digest(expected, signature)


def redact_sensitive(value: Any) -> Any:
    if isinstance(value, dict):
        redacted = {}
        for key, item in value.items():
            key_str = str(key)
            lower = key_str.lower()
            if any(token in lower for token in SENSITIVE_KEYS):
                redacted[key_str] = "[REDACTED]"
            elif lower in {"email", "user_email"} and isinstance(item, str) and "@" in item:
                name, _, domain = item.partition("@")
                redacted[key_str] = f"{name}@[REDACTED]"
            else:
                redacted[key_str] = redact_sensitive(item)
        return redacted
    if isinstance(value, list):
        return [redact_sensitive(item) for item in value]
    if isinstance(value, tuple):
        return tuple(redact_sensitive(item) for item in value)
    return value
