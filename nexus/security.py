from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import os

from .utils import sign_payload, verify_signature


SESSION_TTL_HOURS = 8
MAX_LOGIN_ATTEMPTS = 10


@dataclass(slots=True)
class SessionClaims:
    session_id: str
    user_id: str
    role: str
    institution_id: str
    issued_at: str
    expires_at: str


def password_hash(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 200_000).hex()


def new_salt() -> str:
    return os.urandom(16).hex()


def new_session_token(claims: dict[str, str], signing_key: str) -> str:
    payload = "|".join([claims["session_id"], claims["user_id"], claims["role"], claims["institution_id"], claims["issued_at"], claims["expires_at"]])
    signature = sign_payload(payload, signing_key)
    return f"{payload}|{signature}"


def parse_session_token(token: str, signing_key: str) -> SessionClaims | None:
    try:
        session_id, user_id, role, institution_id, issued_at, expires_at, signature = token.split("|", 6)
    except ValueError:
        return None
    payload = "|".join([session_id, user_id, role, institution_id, issued_at, expires_at])
    if not verify_signature(payload, signature, signing_key):
        return None
    try:
        issued = datetime.fromisoformat(issued_at)
        expires = datetime.fromisoformat(expires_at)
        now = datetime.now(timezone.utc)
        if not issued.tzinfo or not expires.tzinfo or issued > now or expires <= now or expires <= issued:
            return None
    except (ValueError, TypeError):
        return None
    return SessionClaims(session_id, user_id, role, institution_id, issued_at, expires_at)
