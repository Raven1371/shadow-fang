from pathlib import Path

import pytest

from shadow_fang.config import Settings
from shadow_fang.storage import atomic_publish, contained_path, initialize_evidence_root


def test_development_configuration_is_explicit_and_sanitized(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SHADOW_FANG_SECRET_KEY", raising=False)
    settings = Settings.from_environment(development=True)
    assert not settings.production and not settings.secure_cookies
    assert "secret" not in " ".join(settings.sanitized())


def test_production_configuration_rejects_missing_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (
        "SHADOW_FANG_SECRET_KEY", "SHADOW_FANG_SESSION_SECRET", "SHADOW_FANG_CSRF_SECRET",
        "SHADOW_FANG_BOOTSTRAP_TOKEN",
    ):
        monkeypatch.delenv(name, raising=False)
        monkeypatch.delenv(f"{name}_FILE", raising=False)
    with pytest.raises(ValueError, match="required"):
        Settings.from_environment()


def test_configuration_file_precedence_and_secret_rejection(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    configuration = tmp_path / "settings.toml"
    configuration.write_text('[shadow_fang]\nsession_minutes = 60\nevidence_root = "from-file"\n', encoding="utf-8")
    monkeypatch.setenv("SHADOW_FANG_CONFIG_FILE", str(configuration))
    monkeypatch.setenv("SHADOW_FANG_SESSION_MINUTES", "90")
    settings = Settings.from_environment(development=True)
    assert settings.session_minutes == 90
    assert settings.evidence_root == Path("from-file")
    configuration.write_text('[shadow_fang]\nsecret_key = "must-not-be-here"\n', encoding="utf-8")
    with pytest.raises(ValueError, match="secrets must use"):
        Settings.from_environment(development=True)


def test_evidence_layout_boundary_and_atomic_publication(tmp_path: Path) -> None:
    root = tmp_path / "evidence"
    capacity = initialize_evidence_root(root, production=False, minimum_free_bytes=1)
    assert capacity.free_bytes > 0
    staged = root / "staging" / "one.upload"
    staged.write_bytes(b"evidence")
    target = root / "raw" / "one.bin"
    atomic_publish(staged, target, root)
    assert target.read_bytes() == b"evidence"
    with pytest.raises(ValueError, match="escapes"):
        contained_path(root, tmp_path / "outside")
