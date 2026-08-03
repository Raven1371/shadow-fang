# Backup, restore, disaster recovery, upgrade, and rollback

## Application-consistent backup

1. Reject new ingestion and drain active workers.
2. Record the UTC recovery point and current Alembic, Core, schema, and Shadow Evidence versions.
3. Run `pg_dump --format=custom --no-owner --no-privileges` using libpq environment or a protected password file. Never place credentials in scripts or command history.
4. Run the coordinated evidence backup against the quiesced evidence root. It copies raw, quarantined, held, validated, export, manifest, provenance, and configuration metadata files, hashes every copy, and atomically publishes `recovery-manifest.json` with the database-dump hash.
5. Validate backup capacity and retain the previous verified recovery set. Encrypt the backup using owner-managed tooling and credentials when required.

This is application-consistent only while ingestion remains quiesced. It has no claimed RPO or RTO until the Linux recovery workflow measures them.

## Restore exercise

Restore only into an empty database and empty evidence target. Run `pg_restore --exit-on-error --clean --if-exists --no-owner --no-privileges`, restore files, validate every hash, run Alembic/version checks, compare deterministic row counts for users, roles, batches, raw evidence, events, alerts, cases, jobs, holds, and audit records, then check every database storage path against the manifest. Authenticate, export a restored case, validate it with Core, and safely import it with Claw before accepting the restore.

Any missing file, hash mismatch, migration mismatch, omitted quarantine/hold, or database/file disagreement fails recovery. Keep processing stopped and restore the previous verified coordinated set.

## Upgrade and rollback

Upgrade sequence: preflight compatibility and capacity; coordinated backup; drain; install local Core 0.3, Claw 1.6, and Fang 0.3 artifacts; apply transactional migrations; run liveness/readiness, authentication, worker, and Shadow Evidence 0.1.0 checks; then resume. Record every step.

Application-only rollback is supported only while the database schema remains readable by Fang 0.2. Otherwise stop processing and restore the database and evidence from the coordinated pre-upgrade backup. No irreversible migration may be accepted without a tested restore. Zero-downtime rollback is not claimed.
