from pathlib import Path

from sqlalchemy import func, select

from shadow_core.evidence import inspect_package, validate_package
from shadow_fang.evidence import export_case, import_shadow_package
from shadow_fang.models import Asset, Case, Communication, NetworkFlow, NormalizedEvent, RawEvidence, Service


def test_import_store_export_round_trip(factory, evidence_package: Path, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    evidence_root = tmp_path / "protected"
    with factory.begin() as session:
        summary = import_shadow_package(session, evidence_package, evidence_root, "analyst")
        assert summary.raw_sha256
        assert summary.event_count == summary.asset_count == summary.service_count == 1
        assert summary.flow_count == summary.communication_count == 1
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(RawEvidence)) == 1
        assert session.scalar(select(func.count()).select_from(NormalizedEvent)) == 1
        assert session.scalar(select(func.count()).select_from(Asset)) == 1
        assert session.scalar(select(func.count()).select_from(Service)) == 1
        assert session.scalar(select(func.count()).select_from(NetworkFlow)) == 1
        assert session.scalar(select(func.count()).select_from(Communication)) == 1
        assert session.get(Case, "case-1") is not None
        exported = export_case(session, "case-1", tmp_path / "case-1-fang.shadowevidence.zip", "analyst")
        session.commit()
    result = validate_package(exported)
    assert result.valid
    manifest = inspect_package(exported)["manifest"]
    assert manifest["producer"] == "shadow-fang"
    assert manifest["source_count"] == 1
    assert manifest["perspective_count"] == 1


def test_import_is_idempotent(factory, evidence_package: Path, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    with factory.begin() as session:
        first = import_shadow_package(session, evidence_package, tmp_path / "protected")
    with factory.begin() as session:
        second = import_shadow_package(session, evidence_package, tmp_path / "protected")
    assert first == second

