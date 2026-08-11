# Shadow Fang™

Shadow Fang is the Linux-first continuous monitoring and detection product in
the Shadow Ecosystem. This `0.3.0.dev0` single-node development baseline uses FastAPI,
server-rendered Jinja2/HTMX screens, PostgreSQL-backed durable jobs, and a
protected local evidence filesystem. Frontend assets are bundled locally.

Ubuntu 26.04 LTS x86-64 is the primary validated Ubuntu deployment baseline.
Ubuntu 24.04 is not part of the current validated release baseline. Rocky
Linux/RHEL-compatible and Windows completion are separate milestones and are
not implied by Ubuntu readiness.

Shadow Fang monitors and detects. Shadow Claw investigates and validates.
Shadow Core ensures both applications understand the same evidence. The
software recommends; the human decides and implements. Fang never performs
automatic security enforcement.

Development version `0.3.0.dev0` retains durable, bounded PCAP, PCAPNG, and
Suricata EVE ingestion using Claw's narrow reusable adapter library and adds
Linux deployment, secret, storage, recovery, retention, isolation, and
supply-chain hardening. Raw files
remain on the protected evidence filesystem; normalized records, diagnostics,
sensor health, metrics, and parser-bound checkpoints are persisted only after
validated transactional batches. No uploaded file or Suricata rule is executed.

Project-owned material uses PolyForm Noncommercial License 1.0.0. Commercial
use requires a separate written license. Third-party dependencies retain their
own licenses.
