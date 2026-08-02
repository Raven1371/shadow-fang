# Linux MVP Operations

Set unique `SHADOW_FANG_DB_PASSWORD` and `SHADOW_FANG_SECRET_KEY` values before
starting Compose. The application rejects short/default production secrets and
non-PostgreSQL production database URLs. Run migrations before the web or worker
service:

```bash
alembic upgrade head
shadow-fang bootstrap-admin --username OWNER --password 'OWNER-SUPPLIED-PASSWORD'
docker compose -f deploy/docker-compose.yml up --build
```

Bootstrap succeeds only when no user exists. Do not place passwords in shell
history in production; use the deployment secret mechanism. Mount raw evidence
on a protected local filesystem owned by the service account. Uploaded files
are data only and are never executed.

Configured local ingestion directories are future operator-managed collector
inputs. The web interface never accepts an arbitrary filesystem path. Durable
jobs remain in PostgreSQL; failed attempts retain an audit trail and become
dead-letter jobs after the configured limit.

