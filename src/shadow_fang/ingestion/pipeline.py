"""Transactional adapter ingestion with raw preservation and durable checkpoints."""

from __future__ import annotations

import os
import shutil
import tempfile
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from nmap_flow_analyzer.ingestion import PcapAdapter, PcapngAdapter, SuricataEveAdapter
from shadow_core.ingestion import (
    AdapterCheckpoint,
    AdapterContext,
    EvidenceSource,
    IngestionAdapter,
    ResourceBudget,
)
from shadow_core.hashing import sha256_file
from shadow_core.identifiers import stable_identifier

from ..models import (
    IngestionAdapterState,
    IngestionBatch,
    IngestionMetric,
    NormalizedEvent,
    ParserDiagnostic,
    RawEvidence,
    SensorHealth,
)

ADAPTERS: dict[str, type[IngestionAdapter]] = {
    "pcap": PcapAdapter,
    "pcapng": PcapngAdapter,
    "suricata-eve": SuricataEveAdapter,
}


@dataclass(frozen=True)
class IngestionResult:
    batch_id: str
    raw_evidence_id: str
    source_sha256: str
    adapter: str
    status: str
    record_count: int
    diagnostic_count: int
    checkpoint: bytes | None


def _preserve(source: Path, evidence_root: Path, digest: str) -> Path:
    if source.is_symlink() or not source.is_file():
        raise ValueError("uploaded evidence must be a regular non-symlink file")
    evidence_root.mkdir(parents=True, exist_ok=True, mode=0o700)
    destination = evidence_root / digest
    if destination.exists():
        if sha256_file(destination) != digest:
            raise ValueError("raw-evidence hash collision")
        return destination
    descriptor, temporary_name = tempfile.mkstemp(prefix=".fang-evidence-", dir=evidence_root)
    os.close(descriptor)
    temporary = Path(temporary_name)
    try:
        shutil.copyfile(source, temporary)
        if sha256_file(temporary) != digest:
            raise ValueError("raw evidence changed while staging")
        os.replace(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)
    return destination


def _category(record_type: str) -> str:
    if record_type == "suricata.alert":
        return "security_finding"
    if record_type == "suricata.dns":
        return "dns_activity"
    if record_type == "suricata.stats":
        return "system_activity"
    return "network_activity"


def _event_time(value: str | None) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00")) if value else datetime.now(timezone.utc)


def ingest_file(
    session: Session,
    source: Path,
    evidence_root: Path,
    adapter_name: str,
    *,
    tenant_id: str = "default",
    sensor_id: str | None = None,
    strict: bool = True,
    budget: ResourceBudget | None = None,
    checkpoint: AdapterCheckpoint | None = None,
) -> IngestionResult:
    """Ingest one source in the caller's transaction; checkpoint is written last."""
    try:
        adapter_type = ADAPTERS[adapter_name]
    except KeyError as exc:
        raise ValueError(f"unsupported adapter: {adapter_name}") from exc
    resource_budget = budget or ResourceBudget()
    evidence = EvidenceSource(source, sensor_id=sensor_id)
    digest = evidence.sha256(resource_budget)
    batch_id = stable_identifier("ingestion-batch", {"sha256": digest, "adapter": adapter_name})
    raw_id = stable_identifier("raw-evidence", {"sha256": digest})
    preserved = _preserve(source, evidence_root, digest)
    batch = IngestionBatch(id=batch_id, tenant_id=tenant_id, source_type=adapter_name, status="parsing")
    session.merge(batch)
    session.merge(RawEvidence(
        id=raw_id, tenant_id=tenant_id, ingestion_batch_id=batch_id,
        original_name=source.name, storage_path=str(preserved), sha256=digest,
        size=preserved.stat().st_size, media_type="application/octet-stream",
        details={"adapter": adapter_name, "sensor_id": sensor_id},
    ))
    started = time.perf_counter()
    adapter = adapter_type()
    context = AdapterContext(resource_budget, strict, checkpoint=checkpoint)
    count = 0
    for record in adapter.records(evidence, context):
        content: dict[str, Any] = {
            "id": record.id, "category": _category(record.record_type),
            "time": record.observed_at, "record_type": record.record_type,
            "data": dict(record.data),
            "shadow": {
                "independent_source_id": record.independent_source_id,
                "parent_evidence_id": record.parent_evidence_id,
                "analysis_perspective": record.analysis_perspective,
                "raw_sha256": record.raw_sha256,
                "parser_name": record.parser_name, "parser_version": record.parser_version,
                "normalizer_name": record.normalizer_name,
                "normalizer_version": record.normalizer_version,
                "sensor_id": record.sensor_id,
                "location": asdict(record.location),
            },
        }
        session.merge(NormalizedEvent(
            id=record.id, tenant_id=tenant_id, ingestion_batch_id=batch_id,
            category=_category(record.record_type), event_time=_event_time(record.observed_at),
            source_id=record.independent_source_id,
            perspective=record.analysis_perspective, content=content,
        ))
        if record.record_type == "suricata.stats":
            stats = dict(record.data).get("stats", {})
            degraded = bool(stats) and any(
                float(value) > 0 for key, value in _flatten_numbers(stats)
                if any(term in key for term in ("drop", "error", "emerg", "pressure"))
            )
            session.merge(SensorHealth(
                id=stable_identifier("sensor-health", {"event": record.id}), tenant_id=tenant_id,
                batch_id=batch_id, sensor_id=record.sensor_id or "unknown",
                status="degraded" if degraded else "observed-no-degradation",
                observed_at=_event_time(record.observed_at), details={"stats": stats},
            ))
        count += 1
    for index, diagnostic in enumerate(adapter.diagnostics):
        session.merge(ParserDiagnostic(
            id=stable_identifier("parser-diagnostic", {"batch": batch_id, "index": index, "code": diagnostic.code}),
            tenant_id=tenant_id, batch_id=batch_id, severity=str(diagnostic.severity), code=diagnostic.code,
            byte_offset=diagnostic.location.byte_offset,
            record_number=diagnostic.location.line_number or diagnostic.location.packet_number,
            details={"message": diagnostic.message, "limit_name": diagnostic.limit_name},
        ))
    summary = adapter.summary
    if summary is None:
        raise RuntimeError("adapter ended without a summary")
    elapsed = max(time.perf_counter() - started, 1e-9)
    for name, value, unit in (
        ("bytes_per_second", preserved.stat().st_size / elapsed, "bytes/second"),
        ("records_per_second", count / elapsed, "records/second"),
        ("malformed_record_count", len(adapter.diagnostics), "records"),
    ):
        session.merge(IngestionMetric(
            id=stable_identifier("ingestion-metric", {"batch": batch_id, "name": name}),
            tenant_id=tenant_id, batch_id=batch_id, name=name, value=float(value), unit=unit,
        ))
    session.flush()  # normalized records and diagnostics precede durable checkpoint
    serialized_checkpoint = summary.last_checkpoint.serialize() if summary.last_checkpoint else None
    session.merge(IngestionAdapterState(
        id=stable_identifier("adapter-state", {"batch": batch_id, "adapter": adapter_name}),
        tenant_id=tenant_id, batch_id=batch_id, adapter_name=adapter_name,
        adapter_version=adapter.version, source_sha256=digest, status=str(summary.status),
        checkpoint=json_checkpoint(summary.last_checkpoint),
    ))
    persisted_batch = session.get(IngestionBatch, batch_id) or batch
    persisted_batch.status = str(summary.status)
    persisted_batch.completed_at = datetime.now(timezone.utc) if summary.status == "complete" else None
    session.flush()
    return IngestionResult(batch_id, raw_id, digest, adapter_name, str(summary.status), count, len(adapter.diagnostics), serialized_checkpoint)


def json_checkpoint(checkpoint: AdapterCheckpoint | None) -> dict[str, Any]:
    return asdict(checkpoint) if checkpoint else {}


def _flatten_numbers(value: Any, prefix: str = "") -> list[tuple[str, float]]:
    found: list[tuple[str, float]] = []
    if isinstance(value, dict):
        for key, item in value.items():
            found.extend(_flatten_numbers(item, f"{prefix}.{key}"))
    elif isinstance(value, (int, float)) and not isinstance(value, bool):
        found.append((prefix.lower(), float(value)))
    return found
