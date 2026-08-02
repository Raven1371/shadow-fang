# Shadow Fang Threat Model

Primary threats are hostile uploads, ZIP/path attacks, provenance or hash
substitution, parser compromise, raw-evidence disclosure, arbitrary local-path
ingestion, authentication/session/CSRF attacks, brute-force login, unsafe
package export, SQL injection, job replay, retention bypass, and compromised
dependency or container inputs.

Controls include Shadow Core validation before import, bounded streaming upload,
no execution, protected raw filesystem storage, SHA-256 preservation, atomic
file publication, no overwrite on conflicting package IDs, typed SQLAlchemy
queries, tracked migrations, Argon2 password hashing, one-time bootstrap,
expiring opaque sessions, secure same-site cookies, CSRF verification, role
checks, login throttling, audit events, idempotent durable jobs, and
`FOR UPDATE SKIP LOCKED` claiming.

Known limitations: the MVP has no malware scanner, package signatures, external
identity provider, key rotation service, multi-node rate-limit store, complete
tenant isolation, complete Sigma support, or parser sandbox. A reverse proxy
must terminate TLS. Production file permissions, backups, retention, secrets,
and PostgreSQL hardening remain operator responsibilities.

