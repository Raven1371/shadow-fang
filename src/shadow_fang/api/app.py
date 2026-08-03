"""Authenticated server-rendered Shadow Fang MVP."""

from __future__ import annotations

import hashlib
import os
import secrets
import tempfile
from collections.abc import Iterator
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from shadow_core.identifiers import stable_identifier

from ..auth import LoginRateLimiter, hash_password, new_session, require_role, verify_csrf, verify_password
from ..config import Settings
from ..evidence import import_shadow_package
from ..models import (
    Alert, Asset, AuditEvent, BackgroundJob, Base, Case, Collector, CollectorHealth,
    IngestionBatch, NetworkFlow, NormalizedEvent, Role,
    SessionRecord, User, UserRole,
)
from ..storage import initialize_evidence_root


def create_app(settings: Settings, factory: sessionmaker[Session], *, create_schema: bool = False) -> FastAPI:
    initialize_evidence_root(settings.evidence_root, production=settings.production, minimum_free_bytes=1)
    if create_schema:
        Base.metadata.create_all(factory.kw["bind"])
    app = FastAPI(title="Shadow Fang", version="0.3.0.dev0", docs_url=None if settings.production else "/docs")
    package_root = Path(__file__).resolve().parents[1]
    app.mount("/static", StaticFiles(directory=package_root / "static"), name="static")
    templates = Jinja2Templates(directory=package_root / "templates")
    limiter = LoginRateLimiter()

    def database() -> Iterator[Session]:
        with factory() as session:
            yield session

    def current_session(request: Request, session: Session = Depends(database)) -> tuple[User, SessionRecord, set[str]]:
        token = request.cookies.get("shadow_fang_session", "")
        digest = hashlib.sha256(token.encode()).hexdigest()
        record = session.scalar(select(SessionRecord).where(SessionRecord.token_hash == digest))
        if record is None:
            raise HTTPException(401, "authentication required")
        user = session.get(User, record.user_id)
        if user is None or not user.active:
            raise HTTPException(401, "authentication required")
        roles = set(session.scalars(select(Role.name).join(UserRole, UserRole.role_id == Role.id).where(UserRole.user_id == user.id)))
        return user, record, roles

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/health/ready")
    def readiness() -> dict[str, str]:
        try:
            with factory() as session:
                session.execute(select(1))
        except Exception as exc:
            raise HTTPException(503, "database unavailable") from exc
        return {"status": "ok", "database": "connected", "version": "0.3.0.dev0"}

    @app.get("/login", response_class=HTMLResponse)
    def login_form(request: Request) -> HTMLResponse:
        return templates.TemplateResponse(request, "login.html", {})

    @app.post("/login")
    def login(request: Request, username: str = Form(), password: str = Form(), session: Session = Depends(database)) -> RedirectResponse:
        identity = f"{request.client.host if request.client else 'unknown'}:{username.lower()}"
        if not limiter.allow(identity):
            raise HTTPException(429, "too many login attempts")
        user = session.scalar(select(User).where(User.username == username))
        success = user is not None and user.active and verify_password(user.password_hash, password)
        session.add(AuditEvent(
            id=stable_identifier("audit", {"action": "auth.login", "identity": identity, "nonce": secrets.token_hex(8)}),
            actor_id=user.id if success and user else None, action="auth.login", target_type="user",
            target_id=user.id if user else None, details={"success": success},
        ))
        if not success or user is None:
            session.commit()
            raise HTTPException(401, "invalid credentials")
        token, digest, csrf, expires = new_session(settings.session_minutes)
        session.add(SessionRecord(id=stable_identifier("session", {"digest": digest}), user_id=user.id, token_hash=digest, csrf_token=csrf, expires_at=expires))
        session.commit()
        response = RedirectResponse("/", status_code=303)
        response.set_cookie("shadow_fang_session", token, httponly=True, secure=settings.secure_cookies, samesite="strict", max_age=settings.session_minutes * 60)
        response.set_cookie("shadow_fang_csrf", csrf, httponly=False, secure=settings.secure_cookies, samesite="strict", max_age=settings.session_minutes * 60)
        return response

    screens = {
        "": ("Security Overview", None), "events": ("Events", NormalizedEvent),
        "assets": ("Assets", Asset), "network": ("Network", NetworkFlow),
        "alerts": ("Alerts", Alert), "cases": ("Cases", Case),
        "collectors": ("Collectors", Collector), "collector-health": ("Collector Health", CollectorHealth),
        "evidence-imports": ("Evidence Imports", IngestionBatch), "evidence-exports": ("Evidence Exports", BackgroundJob),
        "system-health": ("System Health", AuditEvent),
    }

    @app.get("/{screen:path}", response_class=HTMLResponse)
    def screen(
        request: Request,
        screen: str,
        auth: tuple[User, SessionRecord, set[str]] = Depends(current_session),
        session: Session = Depends(database),
    ) -> HTMLResponse:
        if screen not in screens:
            raise HTTPException(404)
        title, model = screens[screen]
        count = session.scalar(select(func.count()).select_from(model)) if model is not None else 0
        return templates.TemplateResponse(request, "screen.html", {"title": title, "count": count, "user": auth[0]})

    @app.post("/api/evidence/import")
    async def import_evidence(
        request: Request,
        package: UploadFile = File(),
        auth: tuple[User, SessionRecord, set[str]] = Depends(current_session),
        session: Session = Depends(database),
    ) -> dict[str, object]:
        verify_csrf(auth[1].csrf_token, request.headers.get("X-CSRF-Token", ""))
        try:
            require_role(auth[2], {"Admin", "Analyst"})
        except PermissionError as exc:
            raise HTTPException(403, "insufficient role") from exc
        settings.evidence_root.mkdir(parents=True, exist_ok=True, mode=0o700)
        fd, name = tempfile.mkstemp(prefix=".upload-", suffix=".shadowevidence.zip", dir=settings.evidence_root)
        os.close(fd)
        staged = Path(name)
        total = 0
        try:
            with staged.open("wb") as handle:
                while chunk := await package.read(1024 * 1024):
                    total += len(chunk)
                    if total > settings.maximum_upload_bytes:
                        raise HTTPException(413, "upload exceeds limit")
                    handle.write(chunk)
            summary = import_shadow_package(session, staged, settings.evidence_root / "raw", auth[0].id)
            session.commit()
            return summary.__dict__
        finally:
            staged.unlink(missing_ok=True)

    return app


def bootstrap_admin(session: Session, username: str, password: str) -> User:
    if session.scalar(select(User.id).limit(1)) is not None:
        raise ValueError("bootstrap is allowed only when no users exist")
    for name in ("Admin", "Analyst", "Read Only"):
        session.merge(Role(id=name.lower().replace(" ", "-"), name=name))
    user = User(id=stable_identifier("user", {"username": username.lower()}), username=username, password_hash=hash_password(password))
    session.add(user)
    session.flush()
    session.add(UserRole(user_id=user.id, role_id="admin"))
    session.add(AuditEvent(id=stable_identifier("audit", {"action": "auth.bootstrap", "user": user.id}), actor_id=user.id, action="auth.bootstrap", target_type="user", target_id=user.id, details={}))
    return user
