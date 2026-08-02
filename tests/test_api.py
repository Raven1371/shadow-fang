from fastapi.testclient import TestClient

from shadow_fang.api import create_app
from shadow_fang.api.app import bootstrap_admin
from shadow_fang.config import Settings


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

