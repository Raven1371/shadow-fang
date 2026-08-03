# ADR 0009: Large-evidence benchmark methodology

## Context
Scale claims require reproducible Linux measurements without private captures.

## Decision
Generate deterministic, bounded EVE, PCAP, PCAPNG, and Shadow Evidence fixtures from documented seeds. Record host, OS, Python/PostgreSQL and component versions, input sizes, counts, duration, peak memory, CPU where available, temporary growth, and output growth.

## Alternatives considered
Committed large captures increase repository risk. The prior Windows observation is not a Linux baseline.

## Security implications
Fixtures use reserved addresses and synthetic metadata with no credentials or private traffic.

## Operational implications
PR CI runs small tiers; manual/scheduled Linux workflows run larger tiers without publishing artifacts or releases.

## Failure modes
Limit violations, incorrect counts, unbounded growth, or invalid output invalidate the result.

## Rollback
Remove generated temporary fixtures; no production state is changed.

## Known limitations
Initial results establish observations, not arbitrary pass thresholds.
