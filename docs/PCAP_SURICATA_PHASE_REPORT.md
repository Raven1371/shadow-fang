# Shadow Fang PCAP and Suricata phase report

Starting main: `216b29d250b2cb81ff96975d378d6b8a677cd1b1`.
Branch: `develop/pcap-suricata-pipeline-v0.2`.

Fang 0.2.0.dev0 consumes the immutable Claw 1.5 adapter library boundary and
Core 0.2 contracts. It adds transactional raw preservation, idempotent
normalized persistence, durable checkpoints, diagnostics, sensor health, and
operational ingestion metrics. Existing authentication, RBAC, cases, alerts,
and Shadow Evidence behavior remain additive and unchanged.

No native parser dependency, external telemetry, runtime download, tag,
release, package publication, Windows-support claim, rule execution, or
automatic enforcement is introduced.
