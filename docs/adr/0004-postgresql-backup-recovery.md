# ADR 0004: PostgreSQL backup and recovery

## Context
Database metadata and raw evidence must recover to a consistent point.

## Decision
Use PostgreSQL custom-format logical dumps plus a deterministic evidence manifest. Quiesce ingestion for an application-consistent backup, hash every copied file, and restore into an empty target before consistency validation.

## Alternatives considered
Filesystem-only database copies are not portable. Continuous physical replication is beyond the single-node milestone.

## Security implications
Credentials remain in libpq environment or protected files, never command arguments or manifests. Backup encryption is owner-managed.

## Operational implications
Restore tests verify migrations, row counts, hashes, holds, cases, alerts, and ingestion history.

## Failure modes
Dump failure, capacity exhaustion, hash mismatch, missing evidence, or incompatible schema fails the backup/restore.

## Rollback
Retain the prior verified backup until post-restore validation succeeds.

## Known limitations
No claimed RPO/RTO until a Linux disaster-recovery run measures them.
