# ADR 0008: Upgrade and rollback

## Context
Application, schema, and evidence versions evolve independently.

## Decision
Require preflight, verified backup, service drain, application install, transactional migration, health/evidence checks, and recorded outcome. Rollback is supported only while schema compatibility is declared or by restoring the coordinated backup.

## Alternatives considered
Automatic unattended migration removes the owner review and recovery boundary.

## Security implications
Compatibility and hashes are validated before processing resumes; no downgrade bypass is allowed.

## Operational implications
Every migration documents reversibility and downtime. Older Shadow Evidence 0.1.0 remains readable.

## Failure modes
Failed preflight, migration, health, worker, or evidence validation stops the upgrade.

## Rollback
Stop processing, choose application-only rollback when compatible, otherwise restore database and evidence together.

## Known limitations
Zero-downtime upgrades and irreversible migrations are not supported in this phase.
