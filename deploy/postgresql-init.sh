#!/bin/sh
set -eu

psql --set=ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  --set=app_password="$SHADOW_FANG_DB_PASSWORD" --set=database_name="$POSTGRES_DB" <<'SQL'
CREATE ROLE shadow_fang
  LOGIN
  NOSUPERUSER
  NOCREATEDB
  NOCREATEROLE
  NOREPLICATION
  PASSWORD :'app_password';
ALTER DATABASE :"database_name" OWNER TO shadow_fang;
GRANT CONNECT ON DATABASE :"database_name" TO shadow_fang;
GRANT USAGE, CREATE ON SCHEMA public TO shadow_fang;
SQL
