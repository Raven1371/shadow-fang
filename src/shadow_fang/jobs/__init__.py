"""PostgreSQL-backed durable job claiming."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Select, select

from ..models import BackgroundJob

JOB_TYPES = {
    "package_validation",
    "evidence_import",
    "normalization",
    "enrichment",
    "detection_execution",
    "package_export",
    "retention_processing",
    "streaming_ingestion",
}

INGESTION_STAGES = (
    "uploaded", "staged", "hashing", "validating", "parsing", "normalizing",
    "enriching", "correlating", "persisting", "detecting", "complete",
)
INGESTION_TERMINAL_STATES = frozenset({
    "quarantined", "partial", "degraded", "resource_limited",
    "retryable_failure", "permanent_failure", "cancelled",
})


def claim_query() -> Select[tuple[BackgroundJob]]:
    """Return a safe PostgreSQL claim using FOR UPDATE SKIP LOCKED."""
    return (
        select(BackgroundJob)
        .where(
            BackgroundJob.status == "queued",
            BackgroundJob.next_attempt_at <= datetime.now(timezone.utc),
            BackgroundJob.attempt_count < BackgroundJob.max_attempts,
        )
        .order_by(BackgroundJob.next_attempt_at, BackgroundJob.created_at)
        .limit(1)
        .with_for_update(skip_locked=True)
    )


def record_failure(job: BackgroundJob, message: str) -> None:
    job.attempt_count = (job.attempt_count or 0) + 1
    job.last_error = message[:4000]
    job.status = "dead" if job.attempt_count >= job.max_attempts else "queued"


def advance_ingestion_stage(job: BackgroundJob, stage: str) -> None:
    if stage not in INGESTION_STAGES and stage not in INGESTION_TERMINAL_STATES:
        raise ValueError(f"unknown ingestion stage: {stage}")
    current = str(job.payload.get("ingestion_stage", "uploaded"))
    if stage in INGESTION_STAGES and current in INGESTION_STAGES:
        if INGESTION_STAGES.index(stage) < INGESTION_STAGES.index(current):
            raise ValueError("ingestion stage cannot move backwards")
    job.payload = {**job.payload, "ingestion_stage": stage}
    job.status = "completed" if stage == "complete" else stage
