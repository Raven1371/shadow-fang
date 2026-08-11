# Shadow Fang controlled Linux deployment

## Supported topology

The supported production reference is a single Ubuntu 26.04 LTS or Rocky Linux 9 host running Nginx, separate Fang API and worker processes, PostgreSQL 16 or 17, a protected evidence filesystem, and a separate protected backup filesystem. `deploy/docker-compose.yml` implements this topology. Kubernetes, clustering, Windows, external telemetry, and automatic enforcement are not supported in this milestone.

The application binds only to the internal backend network. Nginx terminates owner-supplied TLS, redirects HTTP, limits login requests and 2 GiB uploads, supplies controlled forwarding headers, and exposes `/health`. The administrator source certificate and key remain owner-controlled. For the Compose mount, prepare protected runtime copies owned by proxy UID/GID `101:101`, with the certificate mode 0644 or narrower, the private key mode 0600, and the containing directory traversable but not writable by other users. The proxy runs directly as that unprivileged account on container ports 8080 and 8443 with all capabilities dropped. A self-signed certificate is acceptable only in an isolated lab.

## Configuration and secrets

Precedence is safe built-in defaults, environment configuration, then explicit CLI options. Production requires absolute evidence storage, a dedicated non-superuser PostgreSQL URL, secure cookies, and distinct signing, session, CSRF, and one-time bootstrap values of at least 32 bytes. Every secret supports `NAME_FILE`; secret files must be regular non-symlink files, mode 0600 on Linux, and owned by the Fang runtime UID/GID (`65532:65532` in the Compose topology) so the unprivileged service can read them. Values are never written to diagnostic configuration.

Create the secret files outside the repository, set the path variables shown in `deploy/.env.production.example`, and supply distinct raw `SHADOW_FANG_DB_ADMIN_PASSWORD` and `SHADOW_FANG_DB_PASSWORD` values plus a `SHADOW_FANG_DATABASE_URL` whose application-password component is percent-encoded. The Compose initialization script uses the admin role only to initialize PostgreSQL and creates the application role with `NOSUPERUSER`, `NOCREATEDB`, `NOCREATEROLE`, and `NOREPLICATION`. Validate `docker compose config`, initialize volumes, run `alembic upgrade head`, then start the API and worker. Use the bootstrap token only for the one-time administrator bootstrap and remove it after use. Rotation requires draining services, replacing one owner-controlled file, restarting, invalidating sessions when session material changes, and validating readiness.

## Evidence storage

The evidence root contains `staging`, `raw`, `quarantine`, `validated`, `exports`, `tmp`, and `diagnostics`. Startup rejects symlinked roots, group/other-accessible production roots, low capacity, inode exhaustion, and paths outside the root. Publication is a same-filesystem atomic rename. Evidence is data and is never executed.

## PostgreSQL

Use a dedicated `shadow_fang` login role and a separately controlled migration role where local policy requires it. The application role must not be `postgres` or `root`. Require encrypted connections outside a host-private network. Fang bounds pool size/overflow and sets statement, lock, and idle-transaction timeouts. Operators monitor database size, long transactions, index health, autovacuum/analyze, WAL capacity, and query plans for ingestion, job claiming, alerts, and cases. No superuser extension is required.

## Non-container reference

Install locally built wheels into `/opt/shadow-fang/venv`, store configuration under `/etc/shadow-fang`, data under `/var/lib/shadow-fang`, and backups under a separate `/var/backups/shadow-fang` mount. Run API and worker as an unprivileged `shadowfang` account under systemd with `NoNewPrivileges=yes`, `PrivateTmp=yes`, `ProtectSystem=strict`, `ProtectHome=yes`, `RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6`, bounded `MemoryMax`, `CPUQuota`, `LimitNOFILE`, and write access only to approved data paths. Nginx remains the only externally listening service.

## Closed-network Ubuntu 26.04 installation

Build the transfer set on an approved, networked Ubuntu 26.04 LTS x86-64
staging host that matches the disconnected target. Before disconnecting the
target, install `python3.14-venv` and its operating-system dependencies from
approved Ubuntu media or an internal mirror and verify `python3 -m venv
--help`. The Shadow transfer set does not replace operating-system packages.

For a native Python installation, build Core, Claw, and Fang wheels and use
Fang's pinned `requirements.lock` to download every dependency into one
Python 3.14 wheelhouse. Do not mix wheels built for another Python ABI or
architecture. For the Compose topology, also save the fully built Fang image
and the exact Nginx and PostgreSQL images referenced by
`deploy/docker-compose.yml` with `docker save`. Include the Compose file,
Nginx configuration, PostgreSQL initialization script, this guide, and
`BACKUP_RESTORE_UPGRADE.md`. Do not put passwords, TLS private keys, bootstrap
tokens, or other runtime secrets in the transfer set.

Generate a SHA-256 inventory only after the set is complete:

```bash
find shadow-transfer -type f ! -name SHA256SUMS -print0 \
  | sort -z | xargs -0 sha256sum > shadow-transfer/SHA256SUMS
```

Transfer the directory using approved media. On the disconnected host, verify
the inventory before opening or installing any artifact:

```bash
sha256sum --check shadow-transfer/SHA256SUMS
```

Install the native Python set without an index and confirm dependency health:

```bash
python3 -m venv /opt/shadow-fang/venv
/opt/shadow-fang/venv/bin/python -m pip install \
  --no-index --find-links shadow-transfer/python314-wheelhouse \
  shadow-core==0.3.0.dev0 nmap-flow-analyzer==1.6.0.dev0 \
  shadow-fang==0.3.0.dev0
/opt/shadow-fang/venv/bin/python -m pip check
```

For Compose, load the saved images with `docker load`, verify their IDs against
the staging record, and create fresh owner-controlled secret and TLS files with
the ownership and modes specified above. Set every variable in
`.env.production.example`; percent-encode the application password in
`SHADOW_FANG_DATABASE_URL`. Validate with `docker compose config --quiet`.
Start PostgreSQL first, run `alembic upgrade head` using the Fang image, and
only then start the API, worker, and reverse proxy. Validate HTTPS
`/health/ready`, perform the one-time administrator bootstrap, remove the
bootstrap material, restart the services, and confirm readiness and persisted
row counts. Keep external networking disabled throughout installation and
validation.

Before acceptance, perform the coordinated backup and empty-target restore in
`BACKUP_RESTORE_UPGRADE.md`. Retain the verified transfer inventory, image IDs,
source commit IDs, migration head, SBOMs, and backup hashes with the operator's
release record. A checksum failure, missing wheel or image, attempted index
access, migration failure, or restore mismatch blocks installation.

## Observability

`/health` is a liveness endpoint; `/health/ready` checks database connectivity and reports only safe version state. Operational logs use UTC and job/correlation identifiers and must exclude secrets, tokens, raw packet payloads, and unnecessary evidence content. Rotate proxy, API, worker, and audit logs. Audit records are append-oriented and unavailable for ordinary analyst mutation.
