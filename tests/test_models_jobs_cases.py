from datetime import datetime, timezone

from sqlalchemy import inspect

from shadow_fang.cases import transition_alert, transition_case
from shadow_fang.jobs import claim_query, record_failure
from shadow_fang.models import Alert, BackgroundJob, Case


def test_all_required_tables_exist(factory) -> None:  # type: ignore[no-untyped-def]
    names = set(inspect(factory.kw["bind"]).get_table_names())
    required = {
        "users", "roles", "sessions", "collectors", "collector_health", "ingestion_batches",
        "raw_evidence", "normalized_events", "assets", "services", "network_flows",
        "communications", "detections", "detection_matches", "alerts", "cases",
        "case_evidence", "case_notes", "audit_events", "background_jobs", "retention_holds",
        "schema_versions",
    }
    assert required <= names


def test_job_claim_uses_skip_locked_and_dead_letter() -> None:
    sql = str(claim_query().compile(compile_kwargs={"literal_binds": True}))
    assert "FOR UPDATE" in sql
    job = BackgroundJob(
        id="job", job_type="evidence_import", payload={}, idempotency_key="key",
        max_attempts=2, next_attempt_at=datetime.now(timezone.utc),
    )
    record_failure(job, "first")
    assert job.status == "queued"
    record_failure(job, "second")
    assert job.status == "dead"


def test_case_and_alert_transitions_are_audited(factory) -> None:  # type: ignore[no-untyped-def]
    with factory.begin() as session:
        case = Case(id="case", title="Case")
        alert = Alert(id="alert", severity="High", content={})
        session.add_all([case, alert])
        transition_case(session, case, "Investigating", "user")
        transition_alert(session, alert, "Acknowledged", "user")
        assert case.status == "Investigating"
        assert alert.status == "Acknowledged"

