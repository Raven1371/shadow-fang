"""Database engine and session helpers."""

from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker


def create_database_engine(
    url: str,
    *,
    pool_size: int = 10,
    max_overflow: int = 5,
    statement_timeout_ms: int = 30_000,
    lock_timeout_ms: int = 5_000,
    idle_transaction_timeout_ms: int = 60_000,
) -> Engine:
    options: dict[str, object] = {"pool_pre_ping": True}
    if url.startswith("postgresql+"):
        options.update(pool_size=pool_size, max_overflow=max_overflow, pool_timeout=30, pool_recycle=1_800)
    engine = create_engine(url, **options)
    if url.startswith("postgresql+"):
        @event.listens_for(engine, "connect")
        def configure_connection(dbapi_connection: object, _connection_record: object) -> None:
            with dbapi_connection.cursor() as cursor:  # type: ignore[attr-defined]
                cursor.execute(f"SET statement_timeout = {int(statement_timeout_ms)}")
                cursor.execute(f"SET lock_timeout = {int(lock_timeout_ms)}")
                cursor.execute(f"SET idle_in_transaction_session_timeout = {int(idle_transaction_timeout_ms)}")
    return engine


def session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(engine, expire_on_commit=False)


def session_scope(factory: sessionmaker[Session]) -> Iterator[Session]:
    with factory.begin() as session:
        yield session

