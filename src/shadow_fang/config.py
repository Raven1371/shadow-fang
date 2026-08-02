"""Environment-backed application configuration."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    database_url: str
    evidence_root: Path
    secret_key: str
    secure_cookies: bool = True
    session_minutes: int = 480

    @classmethod
    def from_environment(cls, *, development: bool = False) -> "Settings":
        secret = os.environ.get("SHADOW_FANG_SECRET_KEY", "")
        if len(secret) < 32 or secret.lower() in {"change-me", "development", "secret"}:
            if not development:
                raise ValueError("SHADOW_FANG_SECRET_KEY must be a unique secret of at least 32 characters")
            secret = "development-only-secret-not-for-production"
        database = os.environ.get("SHADOW_FANG_DATABASE_URL", "sqlite+pysqlite:///shadow-fang-dev.db")
        if not development and not database.startswith("postgresql+psycopg://"):
            raise ValueError("production requires a postgresql+psycopg database URL")
        root = Path(os.environ.get("SHADOW_FANG_EVIDENCE_ROOT", "./data/evidence"))
        return cls(database, root, secret, not development)

