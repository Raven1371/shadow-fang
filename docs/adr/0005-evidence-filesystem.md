# ADR 0005: Evidence filesystem layout and permissions

## Context
Hostile evidence must remain data and cannot escape approved storage roots.

## Decision
Use separate staging, raw, quarantine, validated, exports, temporary, diagnostics, and backup directories under canonical roots. Validate ownership-facing mode, free space, inode availability, symlink boundaries, and same-filesystem atomic publication.

## Alternatives considered
One shared writable directory makes lifecycle and access boundaries ambiguous. Object storage is deferred.

## Security implications
Evidence is never executable; path traversal, symlinks, hard-link collisions, and publication outside roots are rejected.

## Operational implications
Startup validates roots and capacity. Failed staging is quarantined or removed according to explicit policy.

## Failure modes
Unsafe permissions, low capacity, inode exhaustion, cross-device rename, or path disagreement fails closed.

## Rollback
Restore the previous directory manifest and permissions before restarting services.

## Known limitations
Network filesystem semantics require operator validation and are not assumed safe.
