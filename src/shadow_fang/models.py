"""PostgreSQL-oriented single-tenant MVP data model."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import JSON, BigInteger, Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

JSON_TYPE = JSON().with_variant(JSONB(), "postgresql")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class TenantMixin:
    tenant_id: Mapped[str] = mapped_column(String(64), default="default", index=True)


class User(TenantMixin, Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    username: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(Text)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Role(Base):
    __tablename__ = "roles"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(32), unique=True)


class UserRole(Base):
    __tablename__ = "user_roles"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    role_id: Mapped[str] = mapped_column(ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True)


class SessionRecord(Base):
    __tablename__ = "sessions"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    csrf_token: Mapped[str] = mapped_column(String(80))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Collector(TenantMixin, Base):
    __tablename__ = "collectors"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(64))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    config: Mapped[dict[str, Any]] = mapped_column(JSON_TYPE, default=dict)


class CollectorHealth(Base):
    __tablename__ = "collector_health"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    collector_id: Mapped[str] = mapped_column(ForeignKey("collectors.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(32), index=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    details: Mapped[dict[str, Any]] = mapped_column(JSON_TYPE, default=dict)


class IngestionBatch(TenantMixin, Base):
    __tablename__ = "ingestion_batches"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    source_type: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(32), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RawEvidence(TenantMixin, Base):
    __tablename__ = "raw_evidence"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    ingestion_batch_id: Mapped[str] = mapped_column(ForeignKey("ingestion_batches.id"), index=True)
    original_name: Mapped[str] = mapped_column(String(512))
    storage_path: Mapped[str] = mapped_column(Text, unique=True)
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    size: Mapped[int] = mapped_column(Integer)
    media_type: Mapped[str] = mapped_column(String(128))
    details: Mapped[dict[str, Any]] = mapped_column(JSON_TYPE, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    __table_args__ = (UniqueConstraint("tenant_id", "sha256", "original_name", name="uq_raw_dedup"),)


class NormalizedEvent(TenantMixin, Base):
    __tablename__ = "normalized_events"
    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    ingestion_batch_id: Mapped[str] = mapped_column(ForeignKey("ingestion_batches.id"), index=True)
    category: Mapped[str] = mapped_column(String(64), index=True)
    event_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    source_id: Mapped[str] = mapped_column(String(100), index=True)
    perspective: Mapped[str] = mapped_column(String(100), index=True)
    content: Mapped[dict[str, Any]] = mapped_column(JSON_TYPE)


class Asset(TenantMixin, Base):
    __tablename__ = "assets"
    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    name: Mapped[str | None] = mapped_column(String(256), index=True)
    address: Mapped[str | None] = mapped_column(String(128), index=True)
    content: Mapped[dict[str, Any]] = mapped_column(JSON_TYPE)


class Service(TenantMixin, Base):
    __tablename__ = "services"
    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    asset_id: Mapped[str | None] = mapped_column(ForeignKey("assets.id"), index=True)
    protocol: Mapped[str | None] = mapped_column(String(32))
    port: Mapped[int | None] = mapped_column(Integer, index=True)
    content: Mapped[dict[str, Any]] = mapped_column(JSON_TYPE)


class NetworkFlow(TenantMixin, Base):
    __tablename__ = "network_flows"
    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    source: Mapped[str | None] = mapped_column(String(256), index=True)
    destination: Mapped[str | None] = mapped_column(String(256), index=True)
    protocol: Mapped[str | None] = mapped_column(String(32))
    destination_port: Mapped[int | None] = mapped_column(Integer)
    observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    content: Mapped[dict[str, Any]] = mapped_column(JSON_TYPE)


class Communication(TenantMixin, Base):
    __tablename__ = "communications"
    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    source: Mapped[str | None] = mapped_column(String(256), index=True)
    destination: Mapped[str | None] = mapped_column(String(256), index=True)
    count: Mapped[int] = mapped_column(Integer, default=1)
    content: Mapped[dict[str, Any]] = mapped_column(JSON_TYPE)


class Detection(TenantMixin, Base):
    __tablename__ = "detections"
    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    version: Mapped[str] = mapped_column(String(32))
    name: Mapped[str] = mapped_column(String(256))
    severity: Mapped[str] = mapped_column(String(32), index=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    rule: Mapped[dict[str, Any]] = mapped_column(JSON_TYPE)
    provenance: Mapped[dict[str, Any]] = mapped_column(JSON_TYPE)
    __table_args__ = (UniqueConstraint("id", "version", name="uq_detection_version"),)


class DetectionMatch(TenantMixin, Base):
    __tablename__ = "detection_matches"
    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    detection_id: Mapped[str] = mapped_column(ForeignKey("detections.id"), index=True)
    event_id: Mapped[str | None] = mapped_column(ForeignKey("normalized_events.id"), index=True)
    matched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    content: Mapped[dict[str, Any]] = mapped_column(JSON_TYPE)


class Alert(TenantMixin, Base):
    __tablename__ = "alerts"
    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    detection_match_id: Mapped[str | None] = mapped_column(ForeignKey("detection_matches.id"))
    status: Mapped[str] = mapped_column(String(32), default="New", index=True)
    severity: Mapped[str] = mapped_column(String(32), index=True)
    assignee_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    content: Mapped[dict[str, Any]] = mapped_column(JSON_TYPE, default=dict)


class Case(TenantMixin, Base):
    __tablename__ = "cases"
    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    title: Mapped[str] = mapped_column(String(300))
    status: Mapped[str] = mapped_column(String(32), default="Open", index=True)
    severity: Mapped[str] = mapped_column(String(32), default="Informational", index=True)
    assignee_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CaseEvidence(Base):
    __tablename__ = "case_evidence"
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), primary_key=True)
    raw_evidence_id: Mapped[str] = mapped_column(ForeignKey("raw_evidence.id", ondelete="CASCADE"), primary_key=True)


class CaseNote(Base):
    __tablename__ = "case_notes"
    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), index=True)
    author_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AuditEvent(TenantMixin, Base):
    __tablename__ = "audit_events"
    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    actor_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), index=True)
    action: Mapped[str] = mapped_column(String(128), index=True)
    target_type: Mapped[str] = mapped_column(String(64))
    target_id: Mapped[str | None] = mapped_column(String(100), index=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    details: Mapped[dict[str, Any]] = mapped_column(JSON_TYPE, default=dict)


class BackgroundJob(TenantMixin, Base):
    __tablename__ = "background_jobs"
    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    job_type: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(32), default="queued", index=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON_TYPE)
    idempotency_key: Mapped[str] = mapped_column(String(160), unique=True)
    attempt_count: Mapped[int] = mapped_column(Integer, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, default=5)
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class RetentionHold(TenantMixin, Base):
    __tablename__ = "retention_holds"
    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    case_id: Mapped[str | None] = mapped_column(ForeignKey("cases.id"), index=True)
    reason: Mapped[str] = mapped_column(Text)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SchemaVersion(Base):
    __tablename__ = "schema_versions"
    component: Mapped[str] = mapped_column(String(100), primary_key=True)
    version: Mapped[str] = mapped_column(String(32))
    applied_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class IngestionAdapterState(TenantMixin, Base):
    __tablename__ = "ingestion_adapter_states"
    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    batch_id: Mapped[str] = mapped_column(ForeignKey("ingestion_batches.id", ondelete="CASCADE"), index=True)
    adapter_name: Mapped[str] = mapped_column(String(100), index=True)
    adapter_version: Mapped[str] = mapped_column(String(40))
    source_sha256: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(40), index=True)
    checkpoint: Mapped[dict[str, Any]] = mapped_column(JSON_TYPE, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    __table_args__ = (UniqueConstraint("batch_id", "adapter_name", "source_sha256", name="uq_adapter_source"),)


class ParserDiagnostic(TenantMixin, Base):
    __tablename__ = "parser_diagnostics"
    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    batch_id: Mapped[str] = mapped_column(ForeignKey("ingestion_batches.id", ondelete="CASCADE"), index=True)
    severity: Mapped[str] = mapped_column(String(32), index=True)
    code: Mapped[str] = mapped_column(String(100), index=True)
    byte_offset: Mapped[int | None] = mapped_column(BigInteger)
    record_number: Mapped[int | None] = mapped_column(BigInteger)
    details: Mapped[dict[str, Any]] = mapped_column(JSON_TYPE, default=dict)


class CaptureInterface(TenantMixin, Base):
    __tablename__ = "capture_interfaces"
    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    raw_evidence_id: Mapped[str] = mapped_column(ForeignKey("raw_evidence.id", ondelete="CASCADE"), index=True)
    section_index: Mapped[int] = mapped_column(Integer)
    interface_index: Mapped[int] = mapped_column(Integer)
    link_type: Mapped[int | None] = mapped_column(Integer)
    timestamp_resolution: Mapped[float | None] = mapped_column(Float)
    details: Mapped[dict[str, Any]] = mapped_column(JSON_TYPE, default=dict)
    __table_args__ = (UniqueConstraint("raw_evidence_id", "section_index", "interface_index", name="uq_capture_interface"),)


class SensorHealth(TenantMixin, Base):
    __tablename__ = "sensor_health"
    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    batch_id: Mapped[str] = mapped_column(ForeignKey("ingestion_batches.id", ondelete="CASCADE"), index=True)
    sensor_id: Mapped[str] = mapped_column(String(100), index=True)
    status: Mapped[str] = mapped_column(String(32), index=True)
    observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    details: Mapped[dict[str, Any]] = mapped_column(JSON_TYPE, default=dict)


class RecordCorrelation(TenantMixin, Base):
    __tablename__ = "record_correlations"
    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    left_event_id: Mapped[str] = mapped_column(ForeignKey("normalized_events.id", ondelete="CASCADE"), index=True)
    right_event_id: Mapped[str] = mapped_column(ForeignKey("normalized_events.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(32), index=True)
    basis: Mapped[str] = mapped_column(String(100))
    details: Mapped[dict[str, Any]] = mapped_column(JSON_TYPE, default=dict)


class IngestionMetric(TenantMixin, Base):
    __tablename__ = "ingestion_metrics"
    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    batch_id: Mapped[str] = mapped_column(ForeignKey("ingestion_batches.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(100), index=True)
    value: Mapped[float] = mapped_column(Float)
    unit: Mapped[str] = mapped_column(String(40))
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


Index("ix_alert_status_created", Alert.status, Alert.created_at)
Index("ix_case_status_updated", Case.status, Case.updated_at)
Index("ix_jobs_claim", BackgroundJob.status, BackgroundJob.next_attempt_at)
Index("ix_adapter_checkpoint", IngestionAdapterState.source_sha256, IngestionAdapterState.status)

