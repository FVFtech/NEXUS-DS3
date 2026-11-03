from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import os
from urllib.parse import urlsplit, parse_qs


@dataclass(slots=True)
class Settings:
    database_path: Path
    session_signing_key: str
    bootstrap_email: str
    bootstrap_password: str
    bootstrap_role: str = "Admin"
    app_name: str = "NEXUS"
    environment: str = "dev"
    timezone: str = "UTC"
    allow_dev_session_login: bool = True
    database_url: str | None = None
    secure_cookies: bool = False
    max_request_bytes: int = 1_048_576
    openid_audience: str | None = None
    openid_jwks_url: str | None = None
    openid_required_scope: str = "nexus:api"
    openid_issuer: str | None = None
    openid_client_id: str | None = None
    openid_client_secret: str | None = None

    @property
    def local_login_enabled(self) -> bool:
        return self.allow_dev_session_login and self.environment in {"dev", "test"}

    def validate_runtime(self) -> None:
        if self.environment not in {"dev", "test"}:
            raise ValueError("This build supports local simulation only. External qualification cannot be granted by environment labels.")
        if not 1 <= self.max_request_bytes <= 16_777_216:
            raise ValueError("request limit must be between 1 byte and 16 MiB")

    def __post_init__(self):
        if self.environment not in {"dev", "test", "sandbox", "staging", "production"}:
            raise ValueError("unknown environment")
        configured_oidc = [self.openid_issuer, self.openid_audience, self.openid_jwks_url]
        if any(configured_oidc):
            from .oidc import trusted_https_url
            if not all(configured_oidc) or not trusted_https_url(self.openid_issuer) or not trusted_https_url(self.openid_jwks_url):
                raise ValueError("OIDC requires HTTPS issuer, API audience and pinned HTTPS JWKS URL")
            if self.openid_client_id and self.openid_audience == self.openid_client_id:
                raise ValueError("OIDC API audience must differ from browser client ID")
        if self.environment not in {"dev", "test"}:
            if not self.database_url or not self.database_url.startswith(("postgres://", "postgresql://")):
                raise ValueError("nondevelopment environments require PostgreSQL")
            parsed = urlsplit(self.database_url)
            sslmode = parse_qs(parsed.query).get("sslmode", [])
            if sslmode != ["verify-full"] or not parsed.hostname or not parsed.username or not parsed.path.strip("/"):
                raise ValueError("nondevelopment PostgreSQL requires sslmode=verify-full, database, host and username")
            if len(self.session_signing_key) < 32 or self.session_signing_key == "dev-only-change-me":
                raise ValueError("nondevelopment environments require a strong session key")
            if self.allow_dev_session_login:
                raise ValueError("development password login is forbidden outside dev/test")
            self.secure_cookies = True

    @classmethod
    def from_env(cls, *, database_url_override: str | None = None) -> "Settings":
        return cls(
            database_path=Path(os.getenv("NEXUS_DATABASE_PATH", "./var/nexus.sqlite3")),
            session_signing_key=os.getenv("NEXUS_SESSION_SIGNING_KEY", "dev-only-change-me"),
            bootstrap_email=os.getenv("NEXUS_BOOTSTRAP_EMAIL", "operator@nexus.local"),
            bootstrap_password=os.getenv("NEXUS_BOOTSTRAP_PASSWORD", "demo-password"),
            bootstrap_role=os.getenv("NEXUS_BOOTSTRAP_ROLE", "Admin"),
            app_name=os.getenv("NEXUS_APP_NAME", "NEXUS"),
            environment=os.getenv("NEXUS_ENVIRONMENT", "dev"),
            timezone=os.getenv("NEXUS_TIMEZONE", "UTC"),
            allow_dev_session_login=os.getenv("NEXUS_ALLOW_DEV_SESSION_LOGIN", "1").strip().lower() in {"1", "true", "yes", "on"},
            database_url=database_url_override or os.getenv("NEXUS_DATABASE_URL"),
            secure_cookies=os.getenv("NEXUS_SECURE_COOKIES", "0") == "1",
            max_request_bytes=int(os.getenv("NEXUS_MAX_REQUEST_BYTES", "1048576")),
            openid_audience=os.getenv("NEXUS_OIDC_AUDIENCE"),
            openid_jwks_url=os.getenv("NEXUS_OIDC_JWKS_URL"),
            openid_required_scope=os.getenv("NEXUS_OIDC_REQUIRED_SCOPE", "nexus:api"),
            openid_issuer=os.getenv("NEXUS_OIDC_ISSUER"),
            openid_client_id=os.getenv("NEXUS_OIDC_CLIENT_ID"),
            openid_client_secret=os.getenv("NEXUS_OIDC_CLIENT_SECRET"),
        )
