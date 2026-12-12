#!/usr/bin/env bash
# Roles bootstrap from reviewed deploy/roles.sql. ON_ERROR_STOP, fail closed.
set -euo pipefail
: "${PGPASSWORD:?PGPASSWORD required}"
export PGSSLMODE=verify-full
export PGSSLROOTCERT=/certs/root.crt
psql -X -v ON_ERROR_STOP=1 -h "${PGHOST:-db}" -U "${PGUSER:-radar_owner}" -d "${PGDATABASE:-radar_r04}" \
  -v target_database="${PGDATABASE:-radar_r04}" -f /deploy/roles.sql
psql -X -v ON_ERROR_STOP=1 -h "${PGHOST:-db}" -U "${PGUSER:-radar_owner}" -d "${PGDATABASE:-radar_r04}" \
  -c "SELECT rolname FROM pg_roles WHERE rolname IN ('radar_public','github_radar_collector') ORDER BY 1"
echo INIT_ROLES_OK
