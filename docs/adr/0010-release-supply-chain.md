# ADR 0010: Release artifact and supply-chain validation

## Context
Release readiness requires traceable dependencies and artifacts without publishing them.

## Decision
Generate CycloneDX JSON SBOMs from installed distributions, deterministic artifact manifests, and SHA-256 checksums. Validate locks, licenses, packaged notices, pinned workflow actions, offline installation, and smoke tests in CI.

## Alternatives considered
An unpinned external SBOM service adds network and trust dependencies. Signing is deferred until an owner-controlled key procedure exists.

## Security implications
Workflows use read-only permissions; no release token, private key, or production credential is used.

## Operational implications
SBOMs and manifests are CI artifacts for review, not published releases.

## Failure modes
Missing attribution, lock drift, unpinned actions, checksum mismatch, or smoke-test failure blocks readiness.

## Rollback
Retain the last validated artifact set; never overwrite published assets during this phase.

## Known limitations
No cryptographic signing or formal reproducible-build guarantee is claimed.
