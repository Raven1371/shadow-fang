"""Audited alert and case status transitions."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from shadow_core.identifiers import stable_identifier

from ..models import Alert, AuditEvent, Case

ALERT_STATES = {"New", "Acknowledged", "Investigating", "Resolved", "Closed", "False Positive"}
CASE_STATES = {"Open", "Triage", "Investigating", "Pending", "Resolved", "Closed"}


def transition_case(session: Session, case: Case, status: str, actor_id: str) -> None:
    if status not in CASE_STATES:
        raise ValueError(f"invalid case status: {status}")
    previous = case.status
    case.status = status
    case.updated_at = datetime.now(timezone.utc)
    session.add(AuditEvent(
        id=stable_identifier("audit", {"case": case.id, "from": previous, "to": status, "at": case.updated_at.isoformat()}),
        actor_id=actor_id, action="case.status", target_type="case", target_id=case.id,
        details={"from": previous, "to": status},
    ))


def transition_alert(session: Session, alert: Alert, status: str, actor_id: str) -> None:
    if status not in ALERT_STATES:
        raise ValueError(f"invalid alert status: {status}")
    previous = alert.status
    alert.status = status
    alert.updated_at = datetime.now(timezone.utc)
    session.add(AuditEvent(
        id=stable_identifier("audit", {"alert": alert.id, "from": previous, "to": status, "at": alert.updated_at.isoformat()}),
        actor_id=actor_id, action="alert.status", target_type="alert", target_id=alert.id,
        details={"from": previous, "to": status},
    ))

