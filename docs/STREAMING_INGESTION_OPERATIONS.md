# Streaming ingestion operations

Jobs progress through uploaded, staged, hashing, validating, parsing,
normalizing, enriching, correlating, persisting, detecting, and complete.
Exceptional states are quarantined, partial, degraded, resource-limited,
retryable failure, permanent failure, and cancelled. Stages cannot move
backward.

Raw regular files are copied atomically to the protected evidence root and
verified by SHA-256. Adapter records use deterministic IDs, so retrying the
same source and adapter merges rather than duplicates. Normalized records and
diagnostics are flushed before adapter state and its parser/source-bound
checkpoint. The caller commits the single transaction; a rollback therefore
cannot leave an advanced checkpoint.

Migration `0002_streaming_ingestion` adds adapter states, parser diagnostics,
capture interfaces, sensor health, record correlation, and ingestion metrics.
Metrics include byte/record rates and malformed counts without payloads or
credentials. Stats with drop/error/emergency/pressure counters produce degraded
sensor health. Missing stats are not represented as healthy.

Linux worker process isolation is the operational boundary for the initial
pure-Python parsers. Native parser dependencies are absent. Deployment should
apply OS-level worker CPU, memory, timeout, staging-directory, and read-only
evidence controls. Windows support and external telemetry remain deferred.
