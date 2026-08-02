import json
from pathlib import Path

from sqlalchemy import func, select

from shadow_core.ingestion import AdapterCheckpoint
from shadow_fang.ingestion import ingest_file
from shadow_fang.jobs import advance_ingestion_stage
from shadow_fang.models import (
    BackgroundJob,
    IngestionAdapterState,
    IngestionBatch,
    NormalizedEvent,
    RawEvidence,
    SensorHealth,
)


def eve_source(tmp_path: Path) -> Path:
    path = tmp_path / "uploaded.bin"
    rows = [
        {"timestamp": "2026-08-02T12:00:00Z", "event_type": "alert", "flow_id": 10, "host": "sensor-a", "alert": {"signature_id": 42}},
        {"timestamp": "2026-08-02T12:00:01Z", "event_type": "stats", "host": "sensor-a", "stats": {"capture": {"kernel_drops": 3}}},
    ]
    path.write_bytes(b"".join(json.dumps(row, sort_keys=True).encode() + b"\n" for row in rows))
    return path


def test_transactional_ingestion_preserves_raw_health_and_checkpoint(factory, tmp_path: Path) -> None:
    evidence_root = tmp_path / "evidence"
    with factory() as session:
        result = ingest_file(session, eve_source(tmp_path), evidence_root, "suricata-eve")
        session.commit()
        assert result.status == "complete" and result.record_count == 2
        assert session.scalar(select(func.count()).select_from(NormalizedEvent)) == 2
        raw = session.get(RawEvidence, result.raw_evidence_id)
        assert raw is not None and Path(raw.storage_path).read_bytes() == (tmp_path / "uploaded.bin").read_bytes()
        health = session.scalar(select(SensorHealth))
        assert health is not None and health.status == "degraded"
        state = session.scalar(select(IngestionAdapterState))
        assert state is not None and state.checkpoint["source_sha256"] == result.source_sha256
        assert result.checkpoint is not None
        assert AdapterCheckpoint.parse(result.checkpoint).record_number == 2


def test_retry_is_idempotent(factory, tmp_path: Path) -> None:
    source = eve_source(tmp_path)
    with factory() as session:
        first = ingest_file(session, source, tmp_path / "evidence", "suricata-eve")
        session.commit()
        second = ingest_file(session, source, tmp_path / "evidence", "suricata-eve")
        session.commit()
        assert first.batch_id == second.batch_id
        assert session.scalar(select(func.count()).select_from(IngestionBatch)) == 1
        assert session.scalar(select(func.count()).select_from(RawEvidence)) == 1
        assert session.scalar(select(func.count()).select_from(NormalizedEvent)) == 2


def test_job_stages_never_move_backwards() -> None:
    job = BackgroundJob(id="job", job_type="streaming_ingestion", status="queued", payload={"ingestion_stage": "uploaded"}, idempotency_key="key")
    advance_ingestion_stage(job, "parsing")
    assert job.payload["ingestion_stage"] == "parsing"
    try:
        advance_ingestion_stage(job, "staged")
    except ValueError as exc:
        assert "backwards" in str(exc)
    else:
        raise AssertionError("backward stage transition was accepted")
