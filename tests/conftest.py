from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from shadow_core.evidence import export_package
from shadow_core.serialization import canonical_json_bytes, canonical_jsonl_bytes
from shadow_fang.models import Base


@pytest.fixture
def factory(tmp_path: Path) -> sessionmaker[Session]:
    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'fang.db'}")
    Base.metadata.create_all(engine)
    return sessionmaker(engine, expire_on_commit=False)


@pytest.fixture
def evidence_package(tmp_path: Path) -> Path:
    timestamp = "2026-08-02T00:00:00.000000Z"
    provenance = [{
        "id": "provenance-1", "independent_source_id": "source-1",
        "analysis_perspective": "nmap", "observation_type": "direct", "raw_sha256": "a" * 64,
    }]
    event = {
        "id": "event-1", "category": "network_activity", "time": timestamp,
        "data": {"src_ip": "10.0.0.1", "dst_ip": "10.0.0.2"},
        "shadow": {"independent_source_id": "source-1", "analysis_perspective": "nmap"},
    }
    payload = {
        "case.json": canonical_json_bytes({"id": "case-1", "title": "Round trip", "created_at": timestamp, "status": "Open"}),
        "evidence/other/nmap.xml": b"<nmaprun/>",
        "normalized/events.jsonl": canonical_jsonl_bytes([event]),
        "assets/entities.json": canonical_json_bytes([{"id": "asset-1", "ip": "10.0.0.2"}]),
        "network/services.json": canonical_json_bytes([{"id": "service-1", "protocol": "tcp", "port": 443}]),
        "network/flows.json": canonical_json_bytes([{"id": "flow-1", "src_ip": "10.0.0.1", "dst_ip": "10.0.0.2", "dst_port": 443}]),
        "network/communications.json": canonical_json_bytes([{"id": "communication-1", "src_ip": "10.0.0.1", "dst_ip": "10.0.0.2", "count": 1}]),
        "alerts/alerts.json": canonical_json_bytes([]),
        "provenance/provenance.json": canonical_json_bytes(provenance),
    }
    fields = {
        "package_id": "package-1", "case_id": "case-1", "created_at": timestamp,
        "created_by": "tests", "producer": "tests", "producer_version": "0.1.0",
        "minimum_reader_version": "0.1.0.dev0", "content_types": ["case", "evidence", "normalized", "assets", "network", "alerts", "provenance"],
        "source_count": 1, "perspective_count": 1, "event_count": 1, "asset_count": 1,
        "flow_count": 1, "service_count": 1, "communication_count": 1,
        "alert_count": 0, "provenance_record_count": 1,
    }
    return export_package(tmp_path / "case-1.shadowevidence.zip", fields, payload)

