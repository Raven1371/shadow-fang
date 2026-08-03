# ADR 0001: Linux deployment topology

## Context
Shadow Fang needs a repeatable single-node Linux deployment without claiming high availability.

## Decision
Support a Compose topology of Nginx, Fang web/API, Fang worker, PostgreSQL, evidence storage, and backup storage. Also document systemd-based non-container deployment. Kubernetes and message brokers are excluded.

## Alternatives considered
A monolithic process weakens isolation. Kubernetes adds unsupported operational scope.

## Security implications
Only Nginx is exposed; services run non-root, without privileged mode or Docker-socket access, and use explicit volumes and minimal capabilities.

## Operational implications
Operators supply secrets and certificates, initialize storage, migrate the database, then bootstrap one administrator.

## Failure modes
Invalid secrets, unsafe storage, unavailable PostgreSQL, or failed migrations stop startup.

## Rollback
Stop services, restore the prior application image and compatible database/evidence backup, then rerun health checks.

## Known limitations
Single-node only; no clustering, multi-region operation, or Windows support.
