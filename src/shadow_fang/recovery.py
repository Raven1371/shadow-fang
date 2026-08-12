"""Coordinated evidence backup and restore primitives."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from shadow_core.hardening import RecoveryManifest, hash_file, recovery_files, validate_recovery_manifest
from shadow_core.identifiers import stable_identifier

from .storage import contained_path


@dataclass(frozen=True)
class RecoveryResult:
    recovery_id: str
    file_count: int
    evidence_bytes: int
    elapsed_seconds: float
    data_loss_boundary: str


def postgresql_backup_command(database_url: str, destination: Path) -> list[str]:
    return ["pg_dump", "--format=custom", "--no-owner", "--no-privileges", "--dbname", database_url, "--file", str(destination)]


def postgresql_restore_command(
    database_url: str,
    source: Path,
    *,
    application_role: str = "shadow_fang",
) -> list[str]:
    """Build a restore command that assigns restored objects to the app role."""
    if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", application_role) is None:
        raise ValueError("application role must be a PostgreSQL identifier")
    return [
        "pg_restore", "--exit-on-error", "--clean", "--if-exists",
        "--no-owner", "--no-privileges", f"--role={application_role}",
        "--dbname", database_url, str(source),
    ]


def run_postgresql_command(command: list[str], *, timeout_seconds: int = 3600) -> None:
    """Run a fixed argv command without a shell; callers supply credentials through libpq."""
    completed = subprocess.run(command, check=False, capture_output=True, text=True, timeout=timeout_seconds, shell=False)
    if completed.returncode:
        diagnostic = (completed.stderr or completed.stdout)[-4000:]
        raise RuntimeError(f"PostgreSQL recovery command failed ({completed.returncode}): {diagnostic}")


def create_coordinated_backup(
    evidence_root: Path,
    database_dump: Path,
    backup_root: Path,
    *,
    created_at: str | None = None,
) -> RecoveryResult:
    """Copy a quiesced evidence tree and database dump into an atomic backup."""
    started = time.monotonic()
    canonical_evidence = evidence_root.resolve(strict=True)
    if backup_root.exists() and backup_root.is_symlink():
        raise ValueError("backup root must not be a symlink")
    backup_root.mkdir(parents=True, exist_ok=True, mode=0o700)
    recovery_id = stable_identifier("recovery", {"database": hash_file(database_dump)[0], "created_at": created_at or "deterministic"})
    destination = backup_root / recovery_id
    if destination.exists():
        raise FileExistsError("recovery identifier collision")
    staging = Path(tempfile.mkdtemp(prefix=".backup-", dir=backup_root))
    try:
        evidence_destination = staging / "evidence"
        evidence_destination.mkdir()
        inputs = [path for path in canonical_evidence.rglob("*") if path.is_file() and not path.is_symlink()]
        for source in inputs:
            relative = source.resolve().relative_to(canonical_evidence)
            target = evidence_destination / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
            if hash_file(source) != hash_file(target):
                raise ValueError(f"backup copy hash mismatch: {relative.as_posix()}")
        dump_target = staging / "database.dump"
        shutil.copyfile(database_dump, dump_target)
        database_hash, database_size = hash_file(dump_target)
        files = recovery_files(evidence_destination, [path for path in evidence_destination.rglob("*") if path.is_file()])
        timestamp = created_at or datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        manifest = RecoveryManifest(recovery_id, timestamp, database_hash, database_size, files)
        (staging / "recovery-manifest.json").write_bytes(manifest.to_bytes())
        staging.replace(destination)
        return RecoveryResult(recovery_id, len(files), sum(item.size for item in files), time.monotonic() - started, "application-consistent quiesced point")
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise


def restore_evidence_backup(backup: Path, target_root: Path) -> RecoveryResult:
    started = time.monotonic()
    if target_root.exists() and any(target_root.iterdir()):
        raise ValueError("restore target must be empty")
    target_root.mkdir(parents=True, exist_ok=True, mode=0o700)
    source_root = backup / "evidence"
    manifest_bytes = (backup / "recovery-manifest.json").read_bytes()
    validate_recovery_manifest(manifest_bytes, source_root)
    document = json.loads(manifest_bytes)
    for entry in document["files"]:
        source = contained_path(source_root, source_root / entry["relative_path"])
        destination = target_root / entry["relative_path"]
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
    validate_recovery_manifest(manifest_bytes, target_root)
    return RecoveryResult(
        document["recovery_id"], len(document["files"]), sum(item["size"] for item in document["files"]),
        time.monotonic() - started, "application-consistent quiesced point",
    )


__all__ = [
    "RecoveryResult", "create_coordinated_backup", "postgresql_backup_command", "postgresql_restore_command",
    "restore_evidence_backup", "run_postgresql_command",
]
