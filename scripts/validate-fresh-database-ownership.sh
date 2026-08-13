#!/bin/sh
set -eu

project_name="${1:-shadow-fang-fresh-ownership}"
compose_file="deploy/docker-compose.yml"

cleanup() {
  docker compose --project-name "$project_name" --file "$compose_file" down --volumes --remove-orphans
}
trap cleanup EXIT HUP INT TERM

# Removing this uniquely named project's volumes before startup guarantees that
# PostgreSQL executes the real /docker-entrypoint-initdb.d initialization path.
cleanup
docker compose --project-name "$project_name" --file "$compose_file" up --detach --no-build postgresql

postgres_container="${project_name}-postgresql-1"
attempt=0
until docker exec "$postgres_container" pg_isready --username shadow_fang --dbname shadow_fang >/dev/null 2>&1; do
  attempt=$((attempt + 1))
  if [ "$attempt" -ge 60 ]; then
    docker compose --project-name "$project_name" --file "$compose_file" logs postgresql
    exit 1
  fi
  sleep 1
done

test "$(docker exec "$postgres_container" psql --tuples-only --no-align --username shadow_fang_admin --dbname postgres \
  --command "select pg_get_userbyid(datdba) from pg_database where datname = 'shadow_fang'")" = shadow_fang

docker compose --project-name "$project_name" --file "$compose_file" run --rm --no-deps web-api alembic upgrade head

test "$(docker exec "$postgres_container" psql --tuples-only --no-align --username shadow_fang_admin --dbname shadow_fang \
  --command "select count(*) from pg_class where relkind = 'r' and relnamespace = 'public'::regnamespace and pg_get_userbyid(relowner) <> 'shadow_fang'")" = 0
test "$(docker exec "$postgres_container" psql --tuples-only --no-align --username shadow_fang_admin --dbname postgres \
  --command "select rolsuper||':'||rolcreatedb||':'||rolcreaterole||':'||rolreplication from pg_roles where rolname = 'shadow_fang'")" = false:false:false:false

docker exec --env PGPASSWORD="$SHADOW_FANG_DB_PASSWORD" "$postgres_container" \
  psql --username shadow_fang --dbname shadow_fang --set=ON_ERROR_STOP=1 <<'SQL'
SELECT count(*) FROM users;
INSERT INTO collectors (id, name, kind, enabled, config, tenant_id)
  VALUES ('fresh-ownership-regression', 'Fresh ownership regression', 'synthetic', true, '{}', 'default');
UPDATE collectors SET name = 'Fresh ownership verified' WHERE id = 'fresh-ownership-regression';
DELETE FROM collectors WHERE id = 'fresh-ownership-regression';
SQL

admin_password="$(openssl rand -hex 24)"
bootstrap_token="$(docker compose --project-name "$project_name" --file "$compose_file" \
  run --rm --no-deps web-api python -c \
  "from pathlib import Path; print(Path('/run/secrets/bootstrap_token').read_text().strip())")"
docker compose --project-name "$project_name" --file "$compose_file" run --rm --no-deps \
  web-api shadow-fang bootstrap-admin --username fresh-owner \
  --password "$admin_password" --token "$bootstrap_token"
docker compose --project-name "$project_name" --file "$compose_file" up --detach --no-build web-api worker

web_container="${project_name}-web-api-1"
attempt=0
until [ "$(docker inspect --format '{{.State.Health.Status}}' "$web_container" 2>/dev/null || true)" = healthy ]; do
  attempt=$((attempt + 1))
  if [ "$attempt" -ge 60 ]; then
    docker compose --project-name "$project_name" --file "$compose_file" logs web-api worker
    exit 1
  fi
  sleep 1
done

docker exec --env VALIDATION_PASSWORD="$admin_password" "$web_container" python -c \
  "import http.client, os, urllib.parse; data=urllib.parse.urlencode({'username':'fresh-owner','password':os.environ['VALIDATION_PASSWORD']}); connection=http.client.HTTPConnection('127.0.0.1',8080,timeout=5); connection.request('POST','/login',data,{'Content-Type':'application/x-www-form-urlencoded'}); response=connection.getresponse(); assert response.status == 303 and response.getheader('Set-Cookie')"
