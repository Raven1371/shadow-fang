import re
from pathlib import Path

import pytest
import yaml
from packaging.version import Version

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


def test_compose_assets_preserve_unprivileged_runtime_boundaries() -> None:
    root = Path(__file__).resolve().parents[1]
    compose = yaml.safe_load((root / "deploy/docker-compose.yml").read_text(encoding="utf-8"))
    fang = compose["x-fang-service"]
    proxy = compose["services"]["reverse-proxy"]
    postgresql = compose["services"]["postgresql"]
    assert fang["user"] == "65532:65532"
    assert fang["image"] == "shadow-fang:${SHADOW_FANG_IMAGE_TAG:-0.3.0}"
    assert fang["tmpfs"] == ["/tmp:size=256m,mode=0700"]
    assert proxy["user"] == "101:101"
    assert proxy["cap_drop"] == ["ALL"] and "cap_add" not in proxy
    assert all("uid=101,gid=101" in item for item in proxy["tmpfs"])
    assert postgresql["environment"]["POSTGRES_USER"] == "shadow_fang_admin"
    assert "postgresql-init.sh" in postgresql["volumes"][1]


def test_container_build_includes_offline_dependencies_and_migrations() -> None:
    root = Path(__file__).resolve().parents[1]
    ignore = (root / ".dockerignore").read_text(encoding="utf-8").splitlines()
    dockerfile = (root / "Dockerfile").read_text(encoding="utf-8")
    initialization = (root / "deploy/postgresql-init.sh").read_text(encoding="utf-8")
    assert "!build/wheelhouse" in ignore and "!build/wheelhouse/**" in ignore
    assert "COPY alembic.ini" in dockerfile and "COPY migrations" in dockerfile
    assert "chmod 0700 /var/lib/shadow-fang/evidence" in dockerfile
    for boundary in ("NOSUPERUSER", "NOCREATEDB", "NOCREATEROLE", "NOREPLICATION"):
        assert boundary in initialization
    assert 'ALTER DATABASE :"database_name" OWNER TO shadow_fang' in initialization
    assert '--set=database_name="$POSTGRES_DB"' in initialization


def test_fresh_database_ownership_regression_is_executed_by_ci() -> None:
    root = Path(__file__).resolve().parents[1]
    workflow = (root / ".github/workflows/linux-ci.yml").read_text(encoding="utf-8")
    validator = (root / "scripts/validate-fresh-database-ownership.sh").read_text(
        encoding="utf-8"
    )
    assert "validate-fresh-database-ownership.sh" in workflow
    for expected in (
        "pg_get_userbyid(datdba)",
        "pg_get_userbyid(relowner)",
        "false:false:false:false",
        "SELECT count(*) FROM users",
        "INSERT INTO collectors",
        "UPDATE collectors",
        "bootstrap-admin",
        "web-api worker",
        "VALIDATION_PASSWORD",
    ):
        assert expected in validator


def test_stable_version_is_consistent_across_current_release_inputs() -> None:
    root = Path(__file__).resolve().parents[1]
    current_inputs = {
        "project": (root / "pyproject.toml").read_text(encoding="utf-8"),
        "package": (root / "src/shadow_fang/__init__.py").read_text(encoding="utf-8"),
        "api": (root / "src/shadow_fang/api/app.py").read_text(encoding="utf-8"),
        "container": (root / "Dockerfile").read_text(encoding="utf-8"),
        "compose": (root / "deploy/docker-compose.yml").read_text(encoding="utf-8"),
        "production_environment": (
            root / "deploy/.env.production.example"
        ).read_text(encoding="utf-8"),
        "current_documentation": (root / "README.md").read_text(encoding="utf-8"),
        "deployment_documentation": (
            root / "docs/PRODUCTION_DEPLOYMENT.md"
        ).read_text(encoding="utf-8"),
        "wheelhouse": (root / "scripts/build-offline-wheelhouse.sh").read_text(
            encoding="utf-8"
        ),
        "inventory": (root / "licenses/DEPENDENCY_LICENSE_INVENTORY.json").read_text(
            encoding="utf-8"
        ),
        "workflow": (root / ".github/workflows/linux-ci.yml").read_text(encoding="utf-8"),
    }
    for name in (
        "project", "package", "api", "compose", "production_environment",
        "current_documentation", "inventory", "workflow",
    ):
        assert "0.3.0" in current_inputs[name]
    for name in ("container", "wheelhouse", "deployment_documentation"):
        assert "0.3.0" in current_inputs[name]
    for content in current_inputs.values():
        assert "0.3.0-rc2" not in content
        assert "0.3.0rc2" not in content


def test_production_image_inputs_derive_from_current_release_version() -> None:
    root = Path(__file__).resolve().parents[1]
    project = (root / "pyproject.toml").read_text(encoding="utf-8")
    human_version = re.search(r'^version = "([^"]+)"$', project, re.MULTILINE)
    assert human_version is not None
    release_version = human_version.group(1)
    assert Version(release_version).public == "0.3.0"

    compose = yaml.safe_load((root / "deploy/docker-compose.yml").read_text(encoding="utf-8"))
    compose_image = compose["x-fang-service"]["image"]
    expected_image = f"shadow-fang:${{SHADOW_FANG_IMAGE_TAG:-{release_version}}}"
    assert compose_image == expected_image

    environment = dict(
        line.split("=", 1)
        for line in (root / "deploy/.env.production.example").read_text(
            encoding="utf-8"
        ).splitlines()
        if line and not line.startswith("#")
    )
    assert environment["SHADOW_FANG_IMAGE_TAG"] == release_version
    assert f"shadow-fang:{environment['SHADOW_FANG_IMAGE_TAG']}" == (
        f"shadow-fang:{release_version}"
    )


def test_python314_database_driver_pin_is_consistent() -> None:
    root = Path(__file__).resolve().parents[1]
    project = (root / "pyproject.toml").read_text(encoding="utf-8")
    lock = (root / "requirements.lock").read_text(encoding="utf-8").splitlines()
    inventory = (root / "licenses/DEPENDENCY_LICENSE_INVENTORY.json").read_text(
        encoding="utf-8"
    )
    assert '"psycopg[binary]==3.2.13"' in project
    assert "psycopg==3.2.13" in lock
    assert "psycopg-binary==3.2.13" in lock
    assert inventory.count('"version": "3.2.13"') == 2


def test_stable_dependency_sources_and_versions_are_immutable_and_consistent() -> None:
    root = Path(__file__).resolve().parents[1]
    project = (root / "pyproject.toml").read_text(encoding="utf-8")
    lock = (root / "requirements.lock").read_text(encoding="utf-8").splitlines()
    inventory = (root / "licenses/DEPENDENCY_LICENSE_INVENTORY.json").read_text(
        encoding="utf-8"
    )
    workflow = (root / ".github/workflows/linux-ci.yml").read_text(encoding="utf-8")
    assert '"shadow-core>=0.3.0,<0.4"' in project
    assert '"nmap-flow-analyzer>=1.6.0,<1.7"' in project
    assert "shadow-core==0.3.0" in lock
    assert "nmap-flow-analyzer==1.6.0" in lock
    assert '"Shadow Core", "version": "0.3.0"' in inventory
    assert '"nmap-flow-analyzer", "version": "1.6.0"' in inventory
    assert workflow.count("7e08b5723bb4ce8d7c149635a38eab474ca17284") == 2
    assert workflow.count("7c9a0e27ab0f256f2822e8c9c3202eeb7cc54386") == 2


def test_ci_supplies_every_required_compose_database_setting() -> None:
    root = Path(__file__).resolve().parents[1]
    workflow = (root / ".github/workflows/linux-ci.yml").read_text(encoding="utf-8")
    compose_validation = workflow.split("name: Validate production Compose topology", 1)[1]
    for name in (
        "SHADOW_FANG_DATABASE_URL",
        "SHADOW_FANG_DB_ADMIN_PASSWORD",
        "SHADOW_FANG_DB_PASSWORD",
    ):
        assert f"{name}=" in compose_validation


def test_closed_network_runbook_covers_required_operator_gates() -> None:
    root = Path(__file__).resolve().parents[1]
    guide = (root / "docs/PRODUCTION_DEPLOYMENT.md").read_text(encoding="utf-8")
    for required in (
        "python3.14-venv",
        "sha256sum --check",
        "--no-index",
        "docker load",
        "alembic upgrade head",
        "BACKUP_RESTORE_UPGRADE.md",
        "stop \\\n  reverse-proxy web-api worker postgresql",
        "openssl rand -hex 32",
        "THIRD_PARTY_NOTICES.md",
        "pip install --upgrade",
        "Closed-network maintenance and troubleshooting",
        "required file must remain present",
    ):
        assert required in guide


def test_restore_runbook_preserves_application_role_ownership() -> None:
    root = Path(__file__).resolve().parents[1]
    runbook = (root / "docs/BACKUP_RESTORE_UPGRADE.md").read_text(encoding="utf-8")
    assert "createdb --owner=shadow_fang" in runbook
    assert "pg_restore --role=shadow_fang" in runbook
    for boundary in ("NOSUPERUSER", "NOCREATEDB", "NOCREATEROLE", "NOREPLICATION"):
        assert boundary in runbook
