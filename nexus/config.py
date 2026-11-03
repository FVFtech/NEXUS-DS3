from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import os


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
    openid_issuer: str | None = None
    openid_client_id: str | None = None
    openid_client_secret: str | None = None

    @property
    def local_login_enabled(self) -> bool:
        return self.allow_dev_session_login and self.environment.strip().lower() in {'dev', 'development', 'local', 'test', 'ci'}

    def validate_runtime(self) -> None:
        if self.environment.strip().lower() not in {'dev', 'development', 'local', 'test', 'ci'}:
            raise ValueError('This build supports local simulation only. Sandbox/testnet/staging/production/mainnet require implemented integrations, durable storage and external qualification; environment labels cannot authorize them.')

    @classmethod
    def from_env(cls) -> "Settings":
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
            openid_issuer=os.getenv("NEXUS_OIDC_ISSUER"),
            openid_client_id=os.getenv("NEXUS_OIDC_CLIENT_ID"),
            openid_client_secret=os.getenv("NEXUS_OIDC_CLIENT_SECRET"),
        )
