# ADR 0002: Reverse proxy and TLS

## Context
The application server must not be directly exposed in production.

## Decision
Use distribution-packaged Nginx for TLS termination, HTTP redirect, bounded uploads, timeouts, forwarded headers, rate limiting, and health routing. Certificates are owner supplied.

## Alternatives considered
Apache is viable but duplicates no existing configuration. Caddy was rejected because the offline dependency path is less predictable.

## Security implications
TLS 1.2/1.3, secure headers, restricted key permissions, trusted proxy handling, and no committed private keys are required.

## Operational implications
Certificate renewal remains an owner operation; logs require rotation and access control.

## Failure modes
Missing certificates, unsafe permissions, invalid configuration, or proxy/app disagreement prevents production start.

## Rollback
Restore the previous validated Nginx configuration and certificate reference; never roll back to direct exposure.

## Known limitations
No automated certificate issuance; self-signed certificates are lab-only.
