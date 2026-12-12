#!/usr/bin/env bash
set -euo pipefail
export PGSSLMODE=verify-full
export PGSSLROOTCERT=/compose/tls/root.crt
psql "host=db port=5432 user=radar_owner dbname=radar_r04 password=${PGPASSWORD} sslmode=verify-full sslrootcert=/compose/tls/root.crt" <<'SQL'
CREATE SCHEMA IF NOT EXISTS public;
SQL
psql "host=db port=5432 user=radar_owner dbname=radar_r04 password=${PGPASSWORD} sslmode=verify-full sslrootcert=/compose/tls/root.crt" -f /compose/../roles.sql 2>/dev/null || \
psql "host=db port=5432 user=radar_owner dbname=radar_r04 password=${PGPASSWORD} sslmode=verify-full sslrootcert=/compose/tls/root.crt" -f /compose/init.sql
echo INIT_OK
