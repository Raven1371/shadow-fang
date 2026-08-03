# ADR 0006: Retention and legal holds

## Context
Deletion must be explicit, auditable, bounded, and subordinate to holds.

## Decision
Default to preservation. Retention requires an enabled policy, supports dry-run, processes bounded batches, and excludes active imports, open case evidence, quarantined evidence, and any active hold.

## Alternatives considered
Age-only filesystem deletion cannot preserve relational or legal constraints.

## Security implications
Canonical path checks prevent traversal; append-oriented audit events record every decision and deletion.

## Operational implications
Capacity warnings do not trigger automatic deletion. Operators review dry runs before enabling cleanup.

## Failure modes
Database/filesystem disagreement stops the batch without silently advancing state.

## Rollback
Restore deleted data from a verified coordinated backup; audit history is retained.

## Known limitations
This is policy enforcement inside one Fang tenant, not external records-management certification.
