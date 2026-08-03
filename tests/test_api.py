from fastapi.testclient import TestClient

from shadow_fang.api import create_app
from shadow_fang.api.app import bootstrap_admin
from shadow_fang.config import Settings
from shadow_fang.auth import hash_password
from shadow_fang.models import User, UserRole


def test_health_and_authenticated_screens(factory, tmp_path) -> None:  # type: ignore[no-untyped-def]
    settings = Settings("sqlite+pysqlite://", tmp_path / "evidence", "development-only-secret-not-for-production", False)
    with factory.begin() as session:
        bootstrap_admin(session, "owner", "correct horse battery staple")
    client = TestClient(create_app(settings, factory))
    assert client.get("/health").json() == {"status": "ok"}
    response = client.post("/login", data={"username": "owner", "password": "correct horse battery staple"}, follow_redirects=False)
    assert response.status_code == 303
    for path in ("/", "/events", "/assets", "/network", "/alerts", "/cases", "/collectors", "/collector-health", "/evidence-imports", "/evidence-exports", "/system-health"):
        page = client.get(path)
        assert page.status_code == 200
        assert "Shadow Fang" in page.text


def test_bootstrap_is_one_time(factory) -> None:  # type: ignore[no-untyped-def]
    with factory.begin() as session:
        bootstrap_admin(session, "owner", "correct horse battery staple")
    try:
        with factory.begin() as session:
            bootstrap_admin(session, "second", "correct horse battery staple")
    except ValueError:
        return
    raise AssertionError("second bootstrap was accepted")


def test_unauthenticated_and_read_only_users_cannot_ingest(factory, tmp_path) -> None:  # type: ignore[no-untyped-def]
    settings = Settings("sqlite+pysqlite://", tmp_path / "evidence", "development-only-secret-not-for-production", False)
    with factory.begin() as session:
        bootstrap_admin(session, "owner", "correct horse battery staple")
        session.add(User(id="readonly-user", username="reader", password_hash=hash_password("correct horse battery staple")))
        session.add(UserRole(user_id="readonly-user", role_id="read-only"))
    client = TestClient(create_app(settings, factory))
    assert client.post("/api/evidence/import").status_code == 401
    login = client.post("/login", data={"username": "reader", "password": "correct horse battery staple"}, follow_redirects=False)
    assert login.status_code == 303
    csrf = client.cookies.get("shadow_fang_csrf")
    response = client.post(
        "/api/evidence/import", headers={"X-CSRF-Token": csrf or ""},
        files={"package": ("empty.shadowevidence.zip", b"not-a-package", "application/zip")},
    )
    assert response.status_code == 403

