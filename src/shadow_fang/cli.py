"""Shadow Fang administrative CLI."""

from __future__ import annotations

import argparse
import secrets
import time
from pathlib import Path

import uvicorn
from sqlalchemy.orm import Session, sessionmaker

from .api.app import bootstrap_admin, create_app
from .config import Settings
from .database import create_database_engine, session_factory
from .evidence.service import export_case, import_shadow_package
from .jobs import claim_query


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="shadow-fang")
    parser.add_argument(
        "--development",
        action="store_true",
        help="allow local SQLite and development-only settings",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    serve = sub.add_parser("serve")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8080)
    sub.add_parser("worker")
    bootstrap = sub.add_parser("bootstrap-admin")
    bootstrap.add_argument("--username", required=True)
    bootstrap.add_argument("--password", required=True)
    bootstrap.add_argument("--token", help="one-time bootstrap token; required in production")
    import_package = sub.add_parser("import-package")
    import_package.add_argument("package", type=Path)
    import_package.add_argument("--evidence-root", type=Path, required=True)
    export = sub.add_parser("export-case")
    export.add_argument("case_id")
    export.add_argument("output", type=Path)
    return parser


def _worker(factory: sessionmaker[Session]) -> int:
    while True:
        with factory.begin() as session:
            job = session.scalar(claim_query())
            if job is not None:
                job.status = "running"
                job.attempt_count += 1
                job.locked_at = __import__("datetime").datetime.now(__import__("datetime").timezone.utc)
        time.sleep(1)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = Settings.from_environment(development=args.development)
    engine = create_database_engine(
        settings.database_url,
        pool_size=settings.database_pool_size,
        max_overflow=settings.database_pool_overflow,
        statement_timeout_ms=settings.statement_timeout_ms,
        lock_timeout_ms=settings.lock_timeout_ms,
        idle_transaction_timeout_ms=settings.idle_transaction_timeout_ms,
    )
    factory = session_factory(engine)
    if args.command == "serve":
        uvicorn.run(create_app(settings, factory), host=args.host, port=args.port)
        return 0
    if args.command == "worker":
        return _worker(factory)
    if args.command == "import-package":
        with factory.begin() as session:
            summary = import_shadow_package(session, args.package, args.evidence_root)
        print(
            f"Imported {summary.package_id} into case {summary.case_id}: "
            f"{summary.event_count} events, {summary.asset_count} assets, "
            f"{summary.service_count} services, {summary.flow_count} flows, "
            f"{summary.communication_count} communications"
        )
        return 0
    if args.command == "export-case":
        with factory.begin() as session:
            exported = export_case(session, args.case_id, args.output)
        print(exported)
        return 0
    if settings.production and (
        not args.token or not settings.bootstrap_token or not secrets.compare_digest(args.token, settings.bootstrap_token)
    ):
        raise SystemExit("production bootstrap token is required and did not match")
    with factory.begin() as session:
        bootstrap_admin(session, args.username, args.password)
    print(f"Bootstrap administrator created: {args.username}")
    return 0
