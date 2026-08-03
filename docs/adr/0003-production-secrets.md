# ADR 0003: Production secret handling

## Context
Production secrets cannot have repository defaults or appear in diagnostics.

## Decision
Accept secrets through environment variables or root/operator-managed files. Validate length, placeholder deny-lists, file type, ownership-facing permissions, and distinct values at startup.

## Alternatives considered
Bundled secrets are unsafe. Requiring an enterprise secret manager would prevent controlled standalone deployment.

## Security implications
Secret values are never logged, exported, or copied into backup metadata. Rotation uses drain, replacement, restart, and session invalidation.

## Operational implications
Operators provision signing, session, CSRF, database, bootstrap, and optional backup-encryption material.

## Failure modes
Missing, weak, duplicated, symlinked, or overly permissive secret files fail closed.

## Rollback
Restore the prior secret version from owner-controlled storage and invalidate affected sessions.

## Known limitations
Enterprise secret-manager adapters are future integration points.
