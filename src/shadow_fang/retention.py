"""Preservation-first, bounded retention planning."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from .models import Case, CaseEvidence, IngestionBatch, RawEvidence, RetentionHold
from .storage import contained_path


@dataclass(frozen=True)
class RetentionPolicy:
    enabled: bool = False
    raw_evidence_days: int | None = None
    batch_size: int = 100

    def validate(self) -> None:
        if self.raw_evidence_days is not None and self.raw_evidence_days < 1:
            raise ValueError("raw evidence retention must be at least one day")
        if not 1 <= self.batch_size <= 1_000:
            raise ValueError("retention batch size must be between 1 and 1000")


@dataclass(frozen=True)
class RetentionCandidate:
    evidence_id: str
    storage_path: str
    sha256: str


def plan_raw_evidence_retention(session: Session, policy: RetentionPolicy, cutoff: datetime) -> tuple[RetentionCandidate, ...]:
    policy.validate()
    if not policy.enabled or policy.raw_evidence_days is None:
        return ()
    held_case = exists(select(CaseEvidence.case_id).join(Case).join(RetentionHold, RetentionHold.case_id == Case.id).where(
        CaseEvidence.raw_evidence_id == RawEvidence.id, RetentionHold.active.is_(True)
    ))
    case_link = exists(select(CaseEvidence.case_id).where(CaseEvidence.raw_evidence_id == RawEvidence.id))
    active_batch = exists(select(IngestionBatch.id).where(
        IngestionBatch.id == RawEvidence.ingestion_batch_id,
        IngestionBatch.status.not_in(("completed", "failed", "quarantined")),
    ))
    rows = session.scalars(select(RawEvidence).where(
        RawEvidence.created_at < cutoff, ~held_case, ~case_link, ~active_batch,
    ).order_by(RawEvidence.created_at, RawEvidence.id).limit(policy.batch_size))
    return tuple(RetentionCandidate(row.id, row.storage_path, row.sha256) for row in rows)


def validate_retention_paths(root: Path, candidates: tuple[RetentionCandidate, ...]) -> None:
    for candidate in candidates:
        path = Path(candidate.storage_path)
        contained_path(root, path)
        if path.is_symlink():
            raise ValueError(f"retention candidate is a symlink: {candidate.evidence_id}")


__all__ = ["RetentionCandidate", "RetentionPolicy", "plan_raw_evidence_retention", "validate_retention_paths"]
