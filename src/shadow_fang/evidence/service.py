"""Shadow Core-backed evidence preservation, import, storage, and export."""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from shadow_core.evidence import export_package, inspect_package, validate_package
from shadow_core.hashing import sha256_file
from shadow_core.identifiers import stable_identifier
from shadow_core.provenance import validate_provenance
from shadow_core.serialization import canonical_json_bytes, canonical_jsonl_bytes, parse_jsonl

from .. import __version__
from ..models import (
    Alert,
    Asset,
    AuditEvent,
    Case,
    CaseEvidence,
    Communication,
    IngestionBatch,
    NetworkFlow,
    NormalizedEvent,
    RawEvidence,
    Service,
)


@dataclass(frozen=True)
class ImportSummary:
    package_id: str
    case_id: str
    raw_sha256: str
    event_count: int
    asset_count: int
    service_count: int
    flow_count: int
    communication_count: int


def _json(archive: zipfile.ZipFile, name: str, default: Any) -> Any:
    try:
        return json.loads(archive.read(name).decode("utf-8"))
    except KeyError:
        return default


def _event_time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _preserve_raw(package: Path, root: Path, package_id: str) -> Path:
    if package.is_symlink() or not package.is_file():
        raise ValueError("uploaded package must be a regular file")
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    destination = root / f"{package_id}.shadowevidence.zip"
    if destination.exists():
        if sha256_file(destination) != sha256_file(package):
            raise ValueError("package ID collision with different raw evidence")
        return destination
    fd, temporary_name = tempfile.mkstemp(prefix=".evidence-stage-", dir=root)
    os.close(fd)
    temporary = Path(temporary_name)
    try:
        shutil.copyfile(package, temporary)
        os.replace(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)
    return destination


def _identifier(record: dict[str, Any], kind: str) -> str:
    return str(record.get("id") or record.get("flow_id") or stable_identifier(kind, record))


def import_shadow_package(session: Session, package: Path, evidence_root: Path, actor_id: str | None = None) -> ImportSummary:
    validation = validate_package(package)
    if not validation.valid:
        raise ValueError("package validation failed: " + "; ".join(issue.message for issue in validation.issues))
    inspection = inspect_package(package)
    manifest = inspection["manifest"]
    package_id = str(manifest["package_id"])
    case_id = str(manifest["case_id"])
    preserved = _preserve_raw(package, evidence_root, package_id)
    raw_hash = sha256_file(preserved)
    batch_id = stable_identifier("ingestion", {"package_id": package_id})
    raw_id = stable_identifier("raw", {"sha256": raw_hash})

    with zipfile.ZipFile(package) as archive:
        case_data = _json(archive, "case.json", {})
        events = parse_jsonl(archive.read("normalized/events.jsonl") if "normalized/events.jsonl" in archive.namelist() else b"")
        assets = _json(archive, "assets/entities.json", [])
        services = _json(archive, "network/services.json", [])
        flows = _json(archive, "network/flows.json", [])
        communications = _json(archive, "network/communications.json", [])
        provenance = _json(archive, "provenance/provenance.json", [])

    session.merge(IngestionBatch(id=batch_id, source_type="shadow-evidence", status="completed", completed_at=datetime.now(timezone.utc)))
    session.merge(RawEvidence(
        id=raw_id, ingestion_batch_id=batch_id, original_name=package.name,
        storage_path=str(preserved), sha256=raw_hash, size=preserved.stat().st_size,
        media_type="application/vnd.shadow-evidence+zip",
        details={"manifest": manifest, "provenance": provenance},
    ))
    session.merge(Case(
        id=case_id, title=str(case_data.get("title", case_id)),
        status=str(case_data.get("status", "Open")), severity="Informational",
    ))
    session.merge(CaseEvidence(case_id=case_id, raw_evidence_id=raw_id))

    for event in events:
        shadow = event.get("shadow", {})
        session.merge(NormalizedEvent(
            id=str(event["id"]), ingestion_batch_id=batch_id,
            category=str(event["category"]), event_time=_event_time(str(event["time"])),
            source_id=str(shadow["independent_source_id"]),
            perspective=str(shadow["analysis_perspective"]), content=event,
        ))
    for record in assets:
        session.merge(Asset(
            id=_identifier(record, "asset"), name=record.get("hostname") or record.get("name"),
            address=record.get("ip") or record.get("address"), content=record,
        ))
    for record in services:
        session.merge(Service(
            id=_identifier(record, "service"), asset_id=None,
            protocol=record.get("protocol"), port=record.get("port"), content=record,
        ))
    for record in flows:
        session.merge(NetworkFlow(
            id=_identifier(record, "flow"), source=record.get("source") or record.get("src_ip"),
            destination=record.get("destination") or record.get("dst_ip"),
            protocol=record.get("protocol"), destination_port=record.get("port") or record.get("dst_port"),
            observed_at=None, content=record,
        ))
    for record in communications:
        session.merge(Communication(
            id=_identifier(record, "communication"), source=record.get("source") or record.get("src_ip"),
            destination=record.get("destination") or record.get("dst_ip"),
            count=int(record.get("count", record.get("successful_count", 1))), content=record,
        ))
    session.merge(AuditEvent(
        id=stable_identifier("audit", {"action": "evidence.import", "package_id": package_id}),
        actor_id=actor_id, action="evidence.import", target_type="case", target_id=case_id,
        details={"package_id": package_id, "raw_sha256": raw_hash},
    ))
    session.flush()
    return ImportSummary(package_id, case_id, raw_hash, len(events), len(assets), len(services), len(flows), len(communications))


def export_case(session: Session, case_id: str, output: Path, actor_id: str | None = None) -> Path:
    case = session.get(Case, case_id)
    if case is None:
        raise ValueError(f"case not found: {case_id}")
    raw_records = list(session.scalars(
        select(RawEvidence).join(CaseEvidence, CaseEvidence.raw_evidence_id == RawEvidence.id).where(CaseEvidence.case_id == case_id)
    ))
    events = [record.content for record in session.scalars(select(NormalizedEvent).order_by(NormalizedEvent.id))]
    assets = [record.content for record in session.scalars(select(Asset).order_by(Asset.id))]
    services = [record.content for record in session.scalars(select(Service).order_by(Service.id))]
    flows = [record.content for record in session.scalars(select(NetworkFlow).order_by(NetworkFlow.id))]
    communications = [record.content for record in session.scalars(select(Communication).order_by(Communication.id))]
    alerts = [record.content for record in session.scalars(select(Alert).order_by(Alert.id))]
    provenance: list[dict[str, Any]] = []
    payload: dict[str, bytes] = {}
    for raw in raw_records:
        provenance.extend(raw.details.get("provenance", []))
        raw_path = Path(raw.storage_path)
        payload[f"evidence/other/imported/{raw.original_name}"] = raw_path.read_bytes()
    lineage = validate_provenance(provenance)
    created_at = datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")
    payload.update({
        "case.json": canonical_json_bytes({"id": case.id, "title": case.title, "created_at": case.created_at.isoformat().replace("+00:00", "Z"), "status": case.status}),
        "normalized/events.jsonl": canonical_jsonl_bytes(events),
        "assets/entities.json": canonical_json_bytes(assets),
        "network/services.json": canonical_json_bytes(services),
        "network/flows.json": canonical_json_bytes(flows),
        "network/communications.json": canonical_json_bytes(communications),
        "alerts/alerts.json": canonical_json_bytes(alerts),
        "detections/rules.json": canonical_json_bytes([]),
        "detections/matches.json": canonical_json_bytes([]),
        "timeline/timeline.json": canonical_json_bytes([]),
        "provenance/provenance.json": canonical_json_bytes(provenance),
        "metadata/export.json": canonical_json_bytes({"exported_at": created_at, "producer": "shadow-fang", "producer_version": __version__}),
    })
    fields = {
        "package_id": stable_identifier("package", {"case_id": case_id, "producer": "shadow-fang", "raw": [raw.sha256 for raw in raw_records]}),
        "case_id": case_id, "created_at": created_at, "created_by": actor_id or "shadow-fang",
        "producer": "shadow-fang", "producer_version": __version__, "minimum_reader_version": "0.1.0.dev0",
        "content_types": sorted({name.split("/", 1)[0] for name in payload}), **lineage,
        "event_count": len(events), "asset_count": len(assets), "flow_count": len(flows),
        "service_count": len(services), "communication_count": len(communications), "alert_count": len(alerts),
    }
    exported = export_package(output, fields, payload)
    session.add(AuditEvent(
        id=stable_identifier("audit", {"action": "evidence.export", "case_id": case_id, "output": output.name}),
        actor_id=actor_id, action="evidence.export", target_type="case", target_id=case_id,
        details={"path": str(output)},
    ))
    session.flush()
    return exported
