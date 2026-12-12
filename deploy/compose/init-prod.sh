#!/usr/bin/env bash
# Owner-only database initialization. Uses env credentials (not argv).
set -euo pipefail
: "${PGPASSWORD:?PGPASSWORD required}"
: "${PGUSER:?PGUSER required}"
: "${PGDATABASE:?PGDATABASE required}"
export PGSSLMODE=verify-full
export PGSSLROOTCERT=/tls/root.crt
PSQL="psql -X -v ON_ERROR_STOP=1 -h ${PGHOST:-db} -U $PGUSER -d $PGDATABASE"

echo "==> Alembic upgrade 0001-0006"
python3 - <<'PY'
import os, sys
sys.path.insert(0, "/src")
from alembic.config import Config
from alembic import command
cfg = Config("/alembic.ini")
cfg.set_main_option("script_location", "/migrations")
url = (
    f"postgresql+psycopg://{os.environ['PGUSER']}:{os.environ['PGPASSWORD']}"
    f"@{os.environ.get('PGHOST','db')}:5432/{os.environ['PGDATABASE']}"
    f"?sslmode=verify-full&sslrootcert=/tls/root.crt"
)
cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
command.upgrade(cfg, "head")
print("ALEMBIC_OK")
PY

echo "==> roles.sql (reviewed contract)"
$PSQL -v target_database="$PGDATABASE" -f /deploy/roles.sql

echo "==> verification"
$PSQL -c "SELECT version_num FROM public.alembic_version"
$PSQL -c "SELECT rolname FROM pg_roles WHERE rolname IN ('radar_public','github_radar_collector') ORDER BY 1"
$PSQL -c "SELECT has_database_privilege('radar_public', current_database(), 'CREATE,TEMP') AS should_be_false"
echo INIT_PROD_OK
