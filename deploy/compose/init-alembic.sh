#!/usr/bin/env bash
# Owner-only schema migration via Alembic. Credentials from env, not argv.
set -euo pipefail
: "${DATABASE_URL:?DATABASE_URL required}"
export PYTHONPATH=/app/src
/app/.venv/bin/python - <<'PY'
import os
from alembic.config import Config
from alembic import command
cfg = Config("/alembic.ini")
cfg.set_main_option("script_location", "/migrations")
url = os.environ["DATABASE_URL"]
cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
command.upgrade(cfg, "head")
print("ALEMBIC_OK")
PY
