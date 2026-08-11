#!/bin/sh
set -eu

psql --set=ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  --set=app_password="$SHADOW_FANG_DB_PASSWORD" <<'SQL'
CREATE ROLE shadow_fang
  LOGIN
  NOSUPERUSER
  NOCREATEDB
  NOCREATEROLE
  NOREPLICATION
  PASSWORD :'app_password';
GRANT CONNECT ON DATABASE shadow_fang TO shadow_fang;
GRANT USAGE, CREATE ON SCHEMA public TO shadow_fang;
SQL
