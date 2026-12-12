#!/usr/bin/env bash
# Executable deployment smoke: production Compose, disposable DB, generated TLS.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
TLS="$ROOT/deploy/compose/tls-prod"
rm -rf "$TLS"
mkdir -p "$TLS"
openssl req -x509 -newkey rsa:2048 -nodes -keyout "$TLS/server.key" -out "$TLS/server.crt" \
  -days 7 -subj "/CN=db" -addext "subjectAltName=DNS:db,IP:127.0.0.1" 2>/dev/null
cp "$TLS/server.crt" "$TLS/root.crt"
chmod 600 "$TLS/server.key"
chmod 644 "$TLS/server.crt" "$TLS/root.crt"

export R04_DB_NAME=radar_smoke
export R04_DB_OWNER_USER=radar_owner
export R04_DB_OWNER_PASSWORD="smoke-owner-$$"
export R04_OWNER_DATABASE_URL="postgresql+psycopg://radar_owner:${R04_DB_OWNER_PASSWORD}@db:5432/radar_smoke?sslmode=verify-full&sslrootcert=/certs/root.crt"
export R04_PUBLIC_DATABASE_URL="postgresql+psycopg://radar_public:smoke-public-$$@db:5432/radar_smoke?sslmode=verify-full&sslrootcert=/certs/root.crt&channel_binding=require"
export R04_PUBLIC_ALLOWED_HOSTS='["localhost","127.0.0.1"]'
# collector disabled: no GITHUB_TOKEN / COLLECTOR_DATABASE_URL required

COMPOSE="docker compose -f docker-compose.prod.yml"
echo "== 1. config validation (collector disabled, no GitHub token) =="
$COMPOSE config >/dev/null
$COMPOSE config --profile collector >/dev/null 2>&1 || true
echo CONFIG_OK

echo "== 2. teardown leftovers =="
docker compose -f docker-compose.yml down -v --remove-orphans >/dev/null 2>&1 || true
$COMPOSE --profile init down -v --remove-orphans >/dev/null 2>&1 || true

echo "== 3. database init =="
$COMPOSE up -d db
sleep 8
$COMPOSE --profile init run --rm migrate
sleep 2
$COMPOSE --profile init run --rm roles
$COMPOSE exec -T db psql -U "$R04_DB_OWNER_USER" -d "$R04_DB_NAME" -c "ALTER ROLE radar_public PASSWORD 'smoke-public-$$'"
echo INIT_OK

echo "== 4. web start + liveness/readiness =="
$COMPOSE up -d web
sleep 8
curl -sfS http://127.0.0.1:${R04_SMOKE_PORT:-18082}/api/v1/health
echo
curl -sfS http://127.0.0.1:${R04_SMOKE_PORT:-18082}/api/v1/ready
echo

echo "== 5. API boundaries =="
curl -sS -o /dev/null -w "spa=%{http_code}\n" http://127.0.0.1:${R04_SMOKE_PORT:-18082}/
curl -sS -o /dev/null -w "repos=%{http_code}\n" http://127.0.0.1:${R04_SMOKE_PORT:-18082}/api/v1/repositories
curl -sS -o /dev/null -w "ai=%{http_code}\n" http://127.0.0.1:${R04_SMOKE_PORT:-18082}/api/v1/ai/status
curl -sS -o /dev/null -w "ws=%{http_code}\n" http://127.0.0.1:${R04_SMOKE_PORT:-18082}/api/v1/workspace/developers
curl -sS -o /dev/null -w "post=%{http_code}\n" -X POST http://127.0.0.1:${R04_SMOKE_PORT:-18082}/api/v1/repositories

echo "== 6. resource limits + localhost bind =="
$COMPOSE ps
docker inspect "$( $COMPOSE ps -q web )" --format '{{json .HostConfig.Memory}} {{json .HostConfig.NanoCpus}}'
ss -lnt | grep -q "127.0.0.1:${R04_SMOKE_PORT:-18082}" && echo BIND_LOCALHOST_OK

echo "== 7. restart/persistence =="
$COMPOSE restart web >/dev/null
sleep 6
curl -sfS http://127.0.0.1:${R04_SMOKE_PORT:-18082}/api/v1/health >/dev/null
echo RESTART_OK

echo "== 8. backup/restore =="
$COMPOSE exec -T db sh -c 'export PGPASSWORD="$POSTGRES_PASSWORD"; pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc -f /tmp/smoke.dump && createdb -U "$POSTGRES_USER" smoke_restore && pg_restore -U "$POSTGRES_USER" -d smoke_restore /tmp/smoke.dump && psql -U "$POSTGRES_USER" -d smoke_restore -t -c "select version_num from alembic_version"'

echo "== 9. clean teardown =="
$COMPOSE --profile init down -v --remove-orphans
echo SMOKE_OK
