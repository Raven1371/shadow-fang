from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from shadow_fang.models import IngestionBatch, RawEvidence
from shadow_fang.recovery import create_coordinated_backup, postgresql_restore_command, restore_evidence_backup
from shadow_fang.retention import RetentionPolicy, plan_raw_evidence_retention


def test_coordinated_evidence_backup_restore_preserves_hashes(tmp_path: Path) -> None:
    evidence = tmp_path / "evidence"
    (evidence / "raw").mkdir(parents=True)
    (evidence / "raw" / "one.bin").write_bytes(b"preserved")
    dump = tmp_path / "database.dump"
    dump.write_bytes(b"synthetic logical dump")
    result = create_coordinated_backup(evidence, dump, tmp_path / "backups", created_at="2026-08-02T00:00:00Z")
    restored = tmp_path / "restored"
    restore = restore_evidence_backup(tmp_path / "backups" / result.recovery_id, restored)
    assert restore.file_count == 1
    assert (restored / "raw" / "one.bin").read_bytes() == b"preserved"


def test_postgresql_restore_assigns_objects_to_application_role(tmp_path: Path) -> None:
    command = postgresql_restore_command(
        "postgresql://shadow_fang_admin@localhost/shadow_fang_restore",
        tmp_path / "database.dump",
    )
    assert "--role=shadow_fang" in command
    assert "--no-owner" in command
    assert "--no-privileges" in command
    with pytest.raises(ValueError, match="PostgreSQL identifier"):
        postgresql_restore_command(
            "postgresql://shadow_fang_admin@localhost/shadow_fang_restore",
            tmp_path / "database.dump",
            application_role="shadow_fang; ALTER ROLE shadow_fang SUPERUSER",
        )


def test_retention_defaults_to_preservation_and_plans_bounded_unlinked_rows(factory) -> None:  # type: ignore[no-untyped-def]
    with factory.begin() as session:
        batch = IngestionBatch(id="old-batch", source_type="test", status="completed")
        session.add(batch)
        session.flush()
        session.add(RawEvidence(
            id="old-raw", ingestion_batch_id=batch.id, original_name="old", storage_path="/evidence/raw/old",
            sha256="a" * 64, size=1, media_type="application/octet-stream",
            created_at=datetime.now(timezone.utc) - timedelta(days=100),
        ))
        session.flush()
        cutoff = datetime.now(timezone.utc) - timedelta(days=30)
        assert plan_raw_evidence_retention(session, RetentionPolicy(), cutoff) == ()
        candidates = plan_raw_evidence_retention(session, RetentionPolicy(True, 30, 10), cutoff)
        assert [item.evidence_id for item in candidates] == ["old-raw"]
