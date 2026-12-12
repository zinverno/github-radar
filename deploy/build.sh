#!/usr/bin/env bash
set -euo pipefail
# Native Render variables also reach builds; refuse secrets before dependency code runs.
python - <<'PY'
import os
for key, value in os.environ.items():
    key = key.upper()
    if value and (
        key.startswith(("COLLECTOR_", "WORKSPACE_", "AI_", "PG"))
        or key.endswith(("DATABASE_URL", "_TOKEN", "_API_KEY", "_SECRET", "_PASSWORD"))
    ):
        raise SystemExit("Build refused: credentials must be absent")
PY
test "$(uv --version | cut -d ' ' -f 2)" = 0.13.6
python -c 'import sys; assert sys.version_info[:2] == (3, 12), sys.version'
# Reviewed Node must be present before any npm bootstrap executes.
test "$(node --version)" = v24.24.0
if test "$(npm --version)" != 12.2.3; then
  npm install --global npm@12.2.3 --ignore-scripts --no-audit --no-fund
fi
test "$(npm --version)" = 12.2.3
# Run from source: avoid an unfrozen, isolated hatchling installation for this app.
uv sync --frozen --no-dev --no-install-project
PYTHONPATH=src .venv/bin/python -m github_radar.native
python deploy/build_frontend.py
