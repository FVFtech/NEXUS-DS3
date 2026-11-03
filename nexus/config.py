from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
from urllib.parse import urlparse

@dataclass(slots=True)
class Settings:
    host: str = "127.0.0.1"
    port: int = 8080
    database_url: str = "sqlite:///./var/nexus.db"
    demo_seed: bool = True
    log_level: str = "INFO"

    @classmethod
    def from_env(cls) -> "Settings":
        default = cls()
        return cls(
            host=os.getenv("NEXUS_HOST", default.host),
            port=int(os.getenv("NEXUS_PORT", str(default.port))),
            database_url=os.getenv("NEXUS_DATABASE_URL", default.database_url),
            demo_seed=os.getenv("NEXUS_DEMO_SEED", "1").strip().lower() not in {"0", "false", "no"},
            log_level=os.getenv("NEXUS_LOG_LEVEL", default.log_level),
        )

    def sqlite_path(self) -> Path:
        parsed = urlparse(self.database_url)
        if parsed.scheme != "sqlite":
            raise ValueError(f"Unsupported database url: {self.database_url}")
        if self.database_url == "sqlite:///:memory:":
            return Path(":memory:")
        raw = parsed.path or ""
        if raw.startswith("//"):
            return Path(raw[1:])
        if raw.startswith("/"):
            candidate = raw.lstrip("/")
            if candidate.startswith("./") or candidate.startswith("../") or candidate.startswith("var/"):
                return Path(candidate)
            return Path("/") / candidate
        return Path(raw)
