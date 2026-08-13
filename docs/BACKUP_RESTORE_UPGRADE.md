# Backup, restore, disaster recovery, upgrade, and rollback

## Application-consistent backup

1. Reject new ingestion and drain active workers.
2. Record the UTC recovery point and current Alembic, Core, schema, and Shadow Evidence versions.
3. Run `pg_dump --format=custom --no-owner --no-privileges` using libpq environment or a protected password file. Never place credentials in scripts or command history.
4. Run the coordinated evidence backup against the quiesced evidence root. It copies raw, quarantined, held, validated, export, manifest, provenance, and configuration metadata files, hashes every copy, and atomically publishes `recovery-manifest.json` with the database-dump hash.
5. Validate backup capacity and retain the previous verified recovery set. Encrypt the backup using owner-managed tooling and credentials when required.

This is application-consistent only while ingestion remains quiesced. It has no claimed RPO or RTO until the Linux recovery workflow measures them.

## Restore exercise

Restore only into a freshly created database and an empty evidence target. The
PostgreSQL administrative role creates the target database, but the target and
every restored application object must be owned by the non-superuser
`shadow_fang` application role. Keep that role `NOSUPERUSER`, `NOCREATEDB`,
`NOCREATEROLE`, and `NOREPLICATION`; ownership of Fang's own database and
objects does not require broader cluster privileges.

Run the administrative commands from a protected operator shell with libpq
credentials supplied through a protected password file or environment. Do not
put a password in these commands. `shadow_fang_admin` executes both commands;
`--owner=shadow_fang` assigns the fresh database to the application role, and
`--role=shadow_fang` causes the restoring administrative session to create all
restored objects as that role:

```bash
createdb --owner=shadow_fang --username=shadow_fang_admin \
  --host=postgresql shadow_fang_restore
pg_restore --role=shadow_fang --username=shadow_fang_admin \
  --host=postgresql --dbname=shadow_fang_restore --exit-on-error \
  --clean --if-exists --no-owner --no-privileges database.dump
```

Do not omit either ownership option or restore as the administrative role
without `--role`: doing so makes tables such as `users` inaccessible to the
application role. Confirm database and table ownership, connect as
`shadow_fang`, exercise normal SELECT/INSERT/UPDATE operations, and recheck the
role attributes before accepting recovery. Then restore files, validate every
hash, run Alembic/version checks, compare deterministic row counts for users,
roles, batches, raw evidence, events, alerts, cases, jobs, holds, and audit
records, and check every database storage path against the manifest.
Authenticate, export a restored case, validate it with Core, and safely import
it with Claw before accepting the restore.

Any missing file, hash mismatch, migration mismatch, omitted quarantine/hold, or database/file disagreement fails recovery. Keep processing stopped and restore the previous verified coordinated set.

## Fresh database ownership lifecycle

On an empty PostgreSQL data volume, the container entrypoint creates the
configured database as `shadow_fang_admin` and then runs
`deploy/postgresql-init.sh`. That one-time initialization creates the
least-privileged `shadow_fang` login and deterministically transfers the
configured database to it before migrations create application objects. Thus
the database and new application objects share the documented application
ownership model. PostgreSQL runs files in `/docker-entrypoint-initdb.d` only
while initializing an empty data directory; ordinary starts with an existing
volume do not repeat the ownership transfer or reset ownership.

## Upgrade and rollback

Upgrade sequence: preflight compatibility and capacity; coordinated backup; drain; install local Core 0.3, Claw 1.6, and Fang 0.3 artifacts; apply transactional migrations; run liveness/readiness, authentication, worker, and Shadow Evidence 0.1.0 checks; then resume. Record every step.

Application-only rollback is supported only while the database schema remains readable by Fang 0.2. Otherwise stop processing and restore the database and evidence from the coordinated pre-upgrade backup. No irreversible migration may be accepted without a tested restore. Zero-downtime rollback is not claimed.
