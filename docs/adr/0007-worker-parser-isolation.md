# ADR 0007: Worker and parser isolation

## Context
PCAP, PCAPNG, EVE, and archives are hostile inputs.

## Decision
Run parsers in separate processes with structured JSON results, bounded temporary directories, wall-clock timeouts, output limits, cancellation, parent validation, and Linux resource limits. Containers/systemd additionally remove network access and capabilities where practical.

## Alternatives considered
In-process parsing cannot enforce hard termination. Privileged namespace or bespoke seccomp management is not portable enough for this phase.

## Security implications
Workers inherit no application secrets, receive read-only evidence paths, never interpolate shell commands, and are killed after timeout.

## Operational implications
Timeouts and resource exhaustion become explicit retryable or terminal job diagnostics.

## Failure modes
Crash, timeout, invalid IPC, excess output, or version mismatch rejects worker output without advancing checkpoints.

## Rollback
Disable the isolated execution option only in documented development mode; production remains fail-closed.

## Known limitations
This is process and OS-resource isolation, not a complete sandbox or proof against kernel defects.
