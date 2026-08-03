"""Validated configuration hierarchy for development and production."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from shadow_core.hardening import read_secret_file, validate_secret


def _secret(name: str, *, required: bool, minimum_bytes: int = 32) -> str | None:
    value = os.environ.get(name)
    file_name = os.environ.get(f"{name}_FILE")
    if value and file_name:
        raise ValueError(f"set only one of {name} and {name}_FILE")
    if file_name:
        value = read_secret_file(Path(file_name), name=name, minimum_bytes=minimum_bytes)
    if value:
        validate_secret(value, name=name, minimum_bytes=minimum_bytes)
        return value
    if required:
        raise ValueError(f"{name} or {name}_FILE is required in production")
    return None


def _positive_integer(name: str, default: int, *, minimum: int = 1, maximum: int) -> int:
    try:
        value = int(os.environ.get(name, str(default)))
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer") from exc
    if not minimum <= value <= maximum:
        raise ValueError(f"{name} must be between {minimum} and {maximum}")
    return value


def _configured_integer(configuration: dict[str, object], name: str, default: int) -> int:
    value = configuration.get(name, default)
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"configuration {name} must be an integer")
    return value


@dataclass(frozen=True)
class Settings:
    database_url: str
    evidence_root: Path
    secret_key: str
    secure_cookies: bool = True
    session_minutes: int = 480
    session_secret: str = ""
    csrf_secret: str = ""
    bootstrap_token: str | None = None
    backup_encryption_credential: str | None = None
    maximum_upload_bytes: int = 2 * 1024 * 1024 * 1024
    database_pool_size: int = 10
    database_pool_overflow: int = 5
    statement_timeout_ms: int = 30_000
    lock_timeout_ms: int = 5_000
    idle_transaction_timeout_ms: int = 60_000
    production: bool = True

    @classmethod
    def from_environment(cls, *, development: bool = False) -> "Settings":
        configuration: dict[str, object] = {}
        configuration_name = os.environ.get("SHADOW_FANG_CONFIG_FILE")
        if configuration_name:
            configuration_path = Path(configuration_name)
            if configuration_path.is_symlink() or not configuration_path.is_file():
                raise ValueError("SHADOW_FANG_CONFIG_FILE must be a regular non-symlink file")
            document = tomllib.loads(configuration_path.read_text(encoding="utf-8"))
            section = document.get("shadow_fang", {})
            if not isinstance(section, dict):
                raise ValueError("configuration [shadow_fang] section must be a table")
            forbidden = {"secret_key", "session_secret", "csrf_secret", "bootstrap_token", "database_password"}
            if forbidden.intersection(section):
                raise ValueError("secrets must use environment or file injection, not the configuration file")
            configuration = section
        if development:
            signing = os.environ.get("SHADOW_FANG_SECRET_KEY", "development-only-signing-secret-0001")
            session = os.environ.get("SHADOW_FANG_SESSION_SECRET", "development-only-session-secret-0002")
            csrf = os.environ.get("SHADOW_FANG_CSRF_SECRET", "development-only-csrf-secret-value-003")
        else:
            signing = _secret("SHADOW_FANG_SECRET_KEY", required=True) or ""
            session = _secret("SHADOW_FANG_SESSION_SECRET", required=True) or ""
            csrf = _secret("SHADOW_FANG_CSRF_SECRET", required=True) or ""
            if len({signing, session, csrf}) != 3:
                raise ValueError("signing, session, and CSRF secrets must be distinct")
        database = os.environ.get(
            "SHADOW_FANG_DATABASE_URL", str(configuration.get("database_url", "sqlite+pysqlite:///shadow-fang-dev.db"))
        )
        if not development:
            parsed = urlsplit(database)
            if parsed.scheme != "postgresql+psycopg" or not parsed.hostname or not parsed.username or not parsed.password:
                raise ValueError("production database URL must use postgresql+psycopg with dedicated credentials")
            if parsed.username.lower() in {"postgres", "root"}:
                raise ValueError("production application must not use a PostgreSQL superuser")
        root = Path(os.environ.get("SHADOW_FANG_EVIDENCE_ROOT", str(configuration.get("evidence_root", "./data/evidence"))))
        if not development and not root.is_absolute():
            raise ValueError("production evidence root must be absolute")
        return cls(
            database_url=database,
            evidence_root=root,
            secret_key=signing,
            session_secret=session,
            csrf_secret=csrf,
            bootstrap_token=None if development else _secret("SHADOW_FANG_BOOTSTRAP_TOKEN", required=True),
            backup_encryption_credential=None if development else _secret("SHADOW_FANG_BACKUP_ENCRYPTION_CREDENTIAL", required=False),
            secure_cookies=not development,
            session_minutes=_positive_integer("SHADOW_FANG_SESSION_MINUTES", _configured_integer(configuration, "session_minutes", 480), maximum=1_440),
            maximum_upload_bytes=_positive_integer("SHADOW_FANG_MAXIMUM_UPLOAD_BYTES", _configured_integer(configuration, "maximum_upload_bytes", 2 * 1024**3), maximum=16 * 1024**3),
            database_pool_size=_positive_integer("SHADOW_FANG_DATABASE_POOL_SIZE", _configured_integer(configuration, "database_pool_size", 10), maximum=100),
            database_pool_overflow=_positive_integer("SHADOW_FANG_DATABASE_POOL_OVERFLOW", _configured_integer(configuration, "database_pool_overflow", 5), minimum=0, maximum=100),
            statement_timeout_ms=_positive_integer("SHADOW_FANG_STATEMENT_TIMEOUT_MS", _configured_integer(configuration, "statement_timeout_ms", 30_000), maximum=600_000),
            lock_timeout_ms=_positive_integer("SHADOW_FANG_LOCK_TIMEOUT_MS", _configured_integer(configuration, "lock_timeout_ms", 5_000), maximum=60_000),
            idle_transaction_timeout_ms=_positive_integer("SHADOW_FANG_IDLE_TRANSACTION_TIMEOUT_MS", _configured_integer(configuration, "idle_transaction_timeout_ms", 60_000), maximum=600_000),
            production=not development,
        )

    def sanitized(self) -> dict[str, object]:
        """Return diagnostic-safe configuration without credentials or secrets."""
        parsed = urlsplit(self.database_url)
        return {
            "database_host": parsed.hostname,
            "database_name": parsed.path.lstrip("/"),
            "evidence_root": str(self.evidence_root),
            "secure_cookies": self.secure_cookies,
            "session_minutes": self.session_minutes,
            "maximum_upload_bytes": self.maximum_upload_bytes,
            "production": self.production,
        }
