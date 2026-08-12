# Shadow Fang controlled Linux deployment

## Supported topology

The supported production reference is a single Ubuntu 26.04 LTS or Rocky Linux 9 host running Nginx, separate Fang API and worker processes, PostgreSQL 16 or 17, a protected evidence filesystem, and a separate protected backup filesystem. `deploy/docker-compose.yml` implements this topology. Kubernetes, clustering, Windows, external telemetry, and automatic enforcement are not supported in this milestone.

The application binds only to the internal backend network. Nginx terminates owner-supplied TLS, redirects HTTP, limits login requests and 2 GiB uploads, supplies controlled forwarding headers, and exposes `/health`. The administrator source certificate and key remain owner-controlled. For the Compose mount, prepare protected runtime copies owned by proxy UID/GID `101:101`, with the certificate mode 0644 or narrower, the private key mode 0600, and the containing directory traversable but not writable by other users. The proxy runs directly as that unprivileged account on container ports 8080 and 8443 with all capabilities dropped. A self-signed certificate is acceptable only in an isolated lab.

## Configuration and secrets

Precedence is safe built-in defaults, environment configuration, then explicit CLI options. Production requires absolute evidence storage, a dedicated non-superuser PostgreSQL URL, secure cookies, and distinct signing, session, CSRF, and one-time bootstrap values of at least 32 bytes. Every secret supports `NAME_FILE`; secret files must be regular non-symlink files, mode 0600 on Linux, and owned by the Fang runtime UID/GID (`65532:65532` in the Compose topology) so the unprivileged service can read them. Values are never written to diagnostic configuration.

Create the secret files outside the repository, set the path variables shown in `deploy/.env.production.example`, and supply distinct raw `SHADOW_FANG_DB_ADMIN_PASSWORD` and `SHADOW_FANG_DB_PASSWORD` values plus a `SHADOW_FANG_DATABASE_URL` whose application-password component is percent-encoded. The Compose initialization script uses the admin role only to initialize PostgreSQL and creates the application role with `NOSUPERUSER`, `NOCREATEDB`, `NOCREATEROLE`, and `NOREPLICATION`. Validate `docker compose config`, initialize volumes, run `alembic upgrade head`, then start the API and worker. Use the bootstrap token only for the one-time administrator bootstrap, then rotate it to a new protected value; the required file must remain present for production startup, while the database prevents a second bootstrap after a user exists. Rotation requires draining services, replacing one owner-controlled file, restarting, invalidating sessions when session material changes, and validating readiness.

## Evidence storage

The evidence root contains `staging`, `raw`, `quarantine`, `validated`, `exports`, `tmp`, and `diagnostics`. Startup rejects symlinked roots, group/other-accessible production roots, low capacity, inode exhaustion, and paths outside the root. Publication is a same-filesystem atomic rename. Evidence is data and is never executed.

## PostgreSQL

Use a dedicated `shadow_fang` login role and a separately controlled migration role where local policy requires it. The application role must not be `postgres` or `root`. Require encrypted connections outside a host-private network. Fang bounds pool size/overflow and sets statement, lock, and idle-transaction timeouts. Operators monitor database size, long transactions, index health, autovacuum/analyze, WAL capacity, and query plans for ingestion, job claiming, alerts, and cases. No superuser extension is required.

## Non-container reference

Install locally built wheels into `/opt/shadow-fang/venv`, store configuration under `/etc/shadow-fang`, data under `/var/lib/shadow-fang`, and backups under a separate `/var/backups/shadow-fang` mount. Run API and worker as an unprivileged `shadowfang` account under systemd with `NoNewPrivileges=yes`, `PrivateTmp=yes`, `ProtectSystem=strict`, `ProtectHome=yes`, `RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6`, bounded `MemoryMax`, `CPUQuota`, `LimitNOFILE`, and write access only to approved data paths. Nginx remains the only externally listening service.

## Closed-network Ubuntu 26.04 installation

Build the transfer set on an approved, networked Ubuntu 26.04 LTS x86-64
staging host that matches the disconnected target. Before disconnecting the
target, install `python3.14-venv`, Docker Engine, the Compose v2 plugin, and
Graphviz from approved Ubuntu media or an internal mirror. Graphviz is required
for Claw SVG/PNG rendering; Core and Fang do not execute it. Verify prerequisites:

```bash
python3 --version                 # Python 3.14.x
python3 -m venv --help
docker version
docker compose version
dot -V
```

The Shadow transfer set does not replace operating-system packages. For a
native Python installation, build Core, Claw, and Fang wheels and use Fang's
pinned `requirements.lock` to download every dependency into one Python 3.14
wheelhouse. Do not mix wheels built for another Python ABI or architecture.

For Compose, tag the fully built image as `shadow-fang:0.3.0-rc1`, then save it
with the exact Nginx and PostgreSQL images referenced by the Compose file:

```bash
docker save --output shadow-transfer/shadow-ecosystem-container-images.tar \
  shadow-fang:0.3.0-rc1 nginx:1.28.0-alpine postgres:17.6
```

Include the Compose file, Nginx configuration, PostgreSQL initialization
script, this guide, and `BACKUP_RESTORE_UPGRADE.md`. Place each product's
generated CycloneDX JSON SBOM, `LICENSE`, `NOTICE`, `THIRD_PARTY_NOTICES.md`,
and `licenses/DEPENDENCY_LICENSE_INVENTORY.json` beside its artifacts. Do not
put passwords, private keys, bootstrap tokens, or runtime secrets in the set.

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
  shadow-core==0.3.0-rc1 nmap-flow-analyzer==1.6.0-rc1 \
  shadow-fang==0.3.0-rc1
/opt/shadow-fang/venv/bin/python -m pip check
```

Load the saved images and compare their IDs with the staging record:

```bash
docker load --input shadow-transfer/shadow-ecosystem-container-images.tar
docker image inspect shadow-fang:0.3.0-rc1 nginx:1.28.0-alpine postgres:17.6 \
  --format '{{.RepoTags}} {{.Id}}'
```

Create fresh owner-controlled secrets on the disconnected host. These commands
write directly to protected files and do not print their values:

```bash
sudo install -d -m 0700 -o 65532 -g 65532 /etc/shadow-fang/secrets
for name in signing-key session-secret csrf-secret bootstrap-token; do
  openssl rand -hex 32 | sudo install -m 0600 -o 65532 -g 65532 \
    /dev/stdin "/etc/shadow-fang/secrets/$name"
done
sudo install -d -m 0700 -o 101 -g 101 /etc/shadow-fang/tls
sudo install -m 0644 -o 101 -g 101 OWNER_CERTIFICATE.pem \
  /etc/shadow-fang/tls/tls.crt
sudo install -m 0600 -o 101 -g 101 OWNER_PRIVATE_KEY.pem \
  /etc/shadow-fang/tls/tls.key
```

Replace `OWNER_*` with approved inputs; never use validation keys in
production. Generate distinct database passwords with the same protected-file
discipline. Export the raw admin and application passwords only for Compose;
percent-encode only the application-password component embedded in
`SHADOW_FANG_DATABASE_URL`. Never commit a populated `.env` file.

For example, store the database values in an operator-owned directory and load
them without printing them. The Python command percent-encodes the application
password rather than modifying the raw initialization value:

```bash
sudo install -d -m 0700 -o root -g root /etc/shadow-fang/database-secrets
for name in admin-password application-password; do
  openssl rand -hex 32 | sudo install -m 0600 -o root -g root \
    /dev/stdin "/etc/shadow-fang/database-secrets/$name"
done
export SHADOW_FANG_DB_ADMIN_PASSWORD="$(sudo cat /etc/shadow-fang/database-secrets/admin-password)"
export SHADOW_FANG_DB_PASSWORD="$(sudo cat /etc/shadow-fang/database-secrets/application-password)"
encoded_password="$(DB_PASSWORD="$SHADOW_FANG_DB_PASSWORD" python3 -c \
  'import os, urllib.parse; print(urllib.parse.quote(os.environ["DB_PASSWORD"], safe=""))')"
export SHADOW_FANG_DATABASE_URL="postgresql+psycopg://shadow_fang:${encoded_password}@postgresql:5432/shadow_fang"
```

Copy `.env.production.example` to an owner-controlled path and set its path and
image-tag variables. Export the three database variables, then run from the
directory containing the transferred Compose and Nginx files:

```bash
docker compose --env-file /etc/shadow-fang/deployment.env config --quiet
docker compose --env-file /etc/shadow-fang/deployment.env up -d postgresql
docker compose --env-file /etc/shadow-fang/deployment.env run --rm web-api \
  alembic upgrade head
docker compose --env-file /etc/shadow-fang/deployment.env up -d \
  web-api worker reverse-proxy
curl --fail --show-error --silent --cacert OWNER_CA.pem \
  https://127.0.0.1/health/ready
```

Perform the one-time administrator bootstrap from a protected interactive
shell, using a unique password supplied by the owner rather than this example:

```bash
read -r -s -p 'Initial administrator password: ' OWNER_PASSWORD; echo
BOOTSTRAP_TOKEN="$(sudo cat /etc/shadow-fang/secrets/bootstrap-token)"
docker compose --env-file /etc/shadow-fang/deployment.env run --rm web-api \
  shadow-fang bootstrap-admin --username OWNER_USERNAME \
  --password "$OWNER_PASSWORD" --token "$BOOTSTRAP_TOKEN"
unset OWNER_PASSWORD BOOTSTRAP_TOKEN
```

Test authentication and the assigned RBAC, then rotate the bootstrap token to a
new protected value. Keep the required file mounted for future startup; the
database rejects another bootstrap after a user exists. For a normal
application-consistent shutdown, stop new ingestion, drain the worker, take the
coordinated backup, then run:

```bash
docker compose --env-file /etc/shadow-fang/deployment.env stop \
  reverse-proxy web-api worker postgresql
```

Start in the order shown above. After restart, require readiness, authentication,
worker processing, unchanged migration head, persisted row counts, and
evidence-hash verification. Keep external networking disabled.

Before acceptance, perform the coordinated backup and clean-target restore in
`BACKUP_RESTORE_UPGRADE.md`. The PostgreSQL administrator must create the
target database with `--owner=shadow_fang` and restore with
`pg_restore --role=shadow_fang`; restoring as the administrator without that
role switch leaves application tables inaccessible. Retain the verified transfer inventory, image IDs,
source commit IDs, migration head, SBOMs, and backup hashes with the operator's
release record. A checksum failure, missing wheel or image, attempted index
access, migration failure, or restore mismatch blocks installation.

## Closed-network maintenance and troubleshooting

Never run `pip install --upgrade`, `docker pull`, or an update command on the
disconnected host. Build a replacement immutable set on the approved staging
host from reviewed commits and updated pinned locks. Regenerate wheels, images,
SBOMs, license inventories, image IDs, and `SHA256SUMS`; validate on a matching
disconnected test host; then transfer it. Retain the previous verified set and
coordinated pre-upgrade backup until upgrade and recovery checks pass.

If installation fails, stop rather than enabling networking. A checksum error
means invalid media or content. A missing distribution usually means a wrong
Python ABI or architecture. An image pull attempt means a tag is absent from
the archive. A rejected database URL commonly means its password was not
percent-encoded. A worker restarting before tables exist means migrations were
not applied before startup. For TLS failures, verify chain, hostname, expiry,
key match, UID/GID, and modes. Diagnose with `docker compose ps`, bounded logs,
`/health`, `/health/ready`, `alembic current`, and `alembic heads` without
printing secrets. Recovery and the no-direct-rollback boundary are defined in
`BACKUP_RESTORE_UPGRADE.md`.

## Observability

`/health` is a liveness endpoint; `/health/ready` checks database connectivity and reports only safe version state. Operational logs use UTC and job/correlation identifiers and must exclude secrets, tokens, raw packet payloads, and unnecessary evidence content. Rotate proxy, API, worker, and audit logs. Audit records are append-oriented and unavailable for ordinary analyst mutation.
