# Shadow Fang controlled Linux deployment

## Supported topology

The supported production reference is a single Ubuntu 24.04 or Rocky Linux 9 host running Nginx, separate Fang API and worker processes, PostgreSQL 16 or 17, a protected evidence filesystem, and a separate protected backup filesystem. `deploy/docker-compose.yml` implements this topology. Kubernetes, clustering, Windows, external telemetry, and automatic enforcement are not supported in this milestone.

The application binds only to the internal backend network. Nginx terminates owner-supplied TLS, redirects HTTP, limits login requests and 2 GiB uploads, supplies controlled forwarding headers, and exposes `/health`. The certificate file should be mode 0644 or narrower and the private key 0600, owned by the deployment administrator. A self-signed certificate is acceptable only in an isolated lab.

## Configuration and secrets

Precedence is safe built-in defaults, environment configuration, then explicit CLI options. Production requires absolute evidence storage, a dedicated non-superuser PostgreSQL URL, secure cookies, and distinct signing, session, CSRF, and one-time bootstrap values of at least 32 bytes. Every secret supports `NAME_FILE`; secret files must be regular non-symlink files and mode 0600 on Linux. Values are never written to diagnostic configuration.

Create the secret files outside the repository, set the path variables shown in `deploy/.env.production.example`, validate `docker compose config`, initialize volumes, run `alembic upgrade head`, then start the API and worker. Use the bootstrap token only for the one-time administrator bootstrap and remove it after use. Rotation requires draining services, replacing one owner-controlled file, restarting, invalidating sessions when session material changes, and validating readiness.

## Evidence storage

The evidence root contains `staging`, `raw`, `quarantine`, `validated`, `exports`, `tmp`, and `diagnostics`. Startup rejects symlinked roots, group/other-accessible production roots, low capacity, inode exhaustion, and paths outside the root. Publication is a same-filesystem atomic rename. Evidence is data and is never executed.

## PostgreSQL

Use a dedicated `shadow_fang` login role and a separately controlled migration role where local policy requires it. The application role must not be `postgres` or `root`. Require encrypted connections outside a host-private network. Fang bounds pool size/overflow and sets statement, lock, and idle-transaction timeouts. Operators monitor database size, long transactions, index health, autovacuum/analyze, WAL capacity, and query plans for ingestion, job claiming, alerts, and cases. No superuser extension is required.

## Non-container reference

Install locally built wheels into `/opt/shadow-fang/venv`, store configuration under `/etc/shadow-fang`, data under `/var/lib/shadow-fang`, and backups under a separate `/var/backups/shadow-fang` mount. Run API and worker as an unprivileged `shadowfang` account under systemd with `NoNewPrivileges=yes`, `PrivateTmp=yes`, `ProtectSystem=strict`, `ProtectHome=yes`, `RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6`, bounded `MemoryMax`, `CPUQuota`, `LimitNOFILE`, and write access only to approved data paths. Nginx remains the only externally listening service.

## Observability

`/health` is a liveness endpoint; `/health/ready` checks database connectivity and reports only safe version state. Operational logs use UTC and job/correlation identifiers and must exclude secrets, tokens, raw packet payloads, and unnecessary evidence content. Rotate proxy, API, worker, and audit logs. Audit records are append-oriented and unavailable for ordinary analyst mutation.
