#!/usr/bin/env bash
# Executable deployment smoke: production Compose, isolated disposable project, generated TLS.
# Never deletes pre-existing production certificates or volumes.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

PORT="${R04_SMOKE_PORT:-18082}"
PROJECT="r04-smoke-$$"
TLS="$(mktemp -d "${TMPDIR:-/tmp}/r04-smoke-tls-XXXXXX")"
WORK="$(mktemp -d "${TMPDIR:-/tmp}/r04-smoke-work-XXXXXX")"
COMPOSE=(docker compose -p "$PROJECT" -f docker-compose.prod.yml)

cleanup() {
  # Tear down only resources created by this invocation.
  "${COMPOSE[@]}" --profile init --profile collector down -v --remove-orphans >/dev/null 2>&1 || true
  rm -rf "$TLS" "$WORK"
}
trap cleanup EXIT

fail() { echo "SMOKE_FAIL $*" >&2; exit 1; }

assert_eq() {
  local label="$1" expected="$2" actual="$3"
  [ "$expected" = "$actual" ] || fail "$label expected=$expected actual=$actual"
  echo "ASSERT_OK $label=$actual"
}

assert_http() {
  local label="$1" expected="$2" url="$3"
  shift 3
  local code
  code=$(curl -sS -o /dev/null -w '%{http_code}' "$@" "$url")
  assert_eq "$label" "$expected" "$code"
}

echo "== 0. endpoint and path isolation =="
if ss -lnt | awk '{print $4}' | grep -Eq "(^|:)${PORT}\$"; then
  fail "test endpoint 127.0.0.1:${PORT} is occupied"
fi
[ -n "${R04_TLS_DIR:-}" ] && fail "R04_TLS_DIR must be unset; smoke generates its own TLS"
echo "ENDPOINT_FREE port=$PORT"
echo "TLS_DIR=$TLS"
echo "PROJECT=$PROJECT"

# Generated TLS in isolated temp dir (never touch deploy/compose/tls-prod).
openssl req -x509 -newkey rsa:2048 -nodes -keyout "$TLS/server.key" -out "$TLS/server.crt" \
  -days 7 -subj "/CN=db" -addext "subjectAltName=DNS:db,IP:127.0.0.1" 2>/dev/null
cp "$TLS/server.crt" "$TLS/root.crt"
chmod 600 "$TLS/server.key"
chmod 644 "$TLS/server.crt" "$TLS/root.crt"

export R04_TLS_DIR="$TLS"
export R04_DB_NAME=radar_smoke
export R04_DB_OWNER_USER=radar_owner
export R04_DB_OWNER_PASSWORD="smoke-owner-$$"
export R04_OWNER_DATABASE_URL="postgresql+psycopg://radar_owner:${R04_DB_OWNER_PASSWORD}@db:5432/radar_smoke?sslmode=verify-full&sslrootcert=/certs/root.crt&channel_binding=require"
export R04_PUBLIC_DATABASE_URL="postgresql+psycopg://radar_public:smoke-public-$$@db:5432/radar_smoke?sslmode=verify-full&sslrootcert=/certs/root.crt&channel_binding=require"
export R04_PUBLIC_ALLOWED_HOSTS='["localhost","127.0.0.1"]'
# collector disabled: no GITHUB_TOKEN / COLLECTOR_DATABASE_URL required

echo "== 1. config validation (collector disabled, no GitHub token) =="
"${COMPOSE[@]}" config >/dev/null || fail "compose config invalid"
# collector profile must not require secrets when disabled
"${COMPOSE[@]}" --profile collector config >/dev/null || fail "collector profile config invalid"
echo CONFIG_OK

echo "== 2. database init (owner DSN uses SCRAM channel binding) =="
"${COMPOSE[@]}" up -d db
for i in $(seq 1 30); do
  "${COMPOSE[@]}" exec -T db pg_isready -U "$R04_DB_OWNER_USER" -d "$R04_DB_NAME" >/dev/null 2>&1 && break
  sleep 1
done
"${COMPOSE[@]}" --profile init run --rm migrate
"${COMPOSE[@]}" --profile init run --rm roles
"${COMPOSE[@]}" exec -T db psql -U "$R04_DB_OWNER_USER" -d "$R04_DB_NAME" -v ON_ERROR_STOP=1 \
  -c "ALTER ROLE radar_public PASSWORD 'smoke-public-$$'"
echo INIT_OK

echo "== 2b. seed fixture data =="
"${COMPOSE[@]}" exec -T db psql -U "$R04_DB_OWNER_USER" -d "$R04_DB_NAME" -v ON_ERROR_STOP=1 \
  -c "INSERT INTO repositories (github_id, name, full_name, owner_login, primary_language, description, html_url, is_fork, is_archived, is_disabled, first_seen_at, last_seen_at) VALUES (990001, 'fixture-repo', 'smoke/fixture-repo', 'smoke', 'Python', 'smoke fixture', 'https://example.invalid/smoke/fixture-repo', false, false, false, now(), now())"
FIXTURE_COUNT=$("${COMPOSE[@]}" exec -T db psql -U "$R04_DB_OWNER_USER" -d "$R04_DB_NAME" -tAc "SELECT count(*) FROM repositories WHERE github_id=990001")
assert_eq "fixture_insert" "1" "$FIXTURE_COUNT"

echo "== 3. web start + liveness/readiness =="
"${COMPOSE[@]}" up -d web
for i in $(seq 1 30); do
  curl -sfS "http://127.0.0.1:${PORT}/api/v1/health" >/dev/null 2>&1 && break
  sleep 1
done
HEALTH=$(curl -sS "http://127.0.0.1:${PORT}/api/v1/health")
echo "health=$HEALTH"
echo "$HEALTH" | grep -q '"status":"ok"' || fail "health payload $HEALTH"
READY=$(curl -sS "http://127.0.0.1:${PORT}/api/v1/ready")
echo "ready=$READY"
echo "$READY" | grep -q '"status":"ready"' || fail "ready payload $READY"
echo LIVENESS_OK

echo "== 4. API boundaries (asserted status codes) =="
assert_http spa 200 "http://127.0.0.1:${PORT}/"
assert_http repos 200 "http://127.0.0.1:${PORT}/api/v1/repositories"
assert_http ai 404 "http://127.0.0.1:${PORT}/api/v1/ai/status"
assert_http ws 404 "http://127.0.0.1:${PORT}/api/v1/workspace/developers"
assert_http post 405 "http://127.0.0.1:${PORT}/api/v1/repositories" -X POST
echo BOUNDARIES_OK

echo "== 5. resource limits + localhost-only bind =="
WEB_ID=$("${COMPOSE[@]}" ps -q web)
[ -n "$WEB_ID" ] || fail "web container missing"
MEM=$(docker inspect "$WEB_ID" --format '{{.HostConfig.Memory}}')
CPUS=$(docker inspect "$WEB_ID" --format '{{.HostConfig.NanoCpus}}')
assert_eq "web_memory_bytes" "536870912" "$MEM"
assert_eq "web_nanocpus" "1000000000" "$CPUS"

DB_ID=$("${COMPOSE[@]}" ps -q db)
DB_MEM=$(docker inspect "$DB_ID" --format '{{.HostConfig.Memory}}')
assert_eq "db_memory_bytes" "1073741824" "$DB_MEM"

# Localhost-only: published port must be 127.0.0.1, never 0.0.0.0
PUBLISH=$(docker inspect "$WEB_ID" --format '{{json .HostConfig.PortBindings}}')
echo "port_bindings=$PUBLISH"
echo "$PUBLISH" | grep -q '127.0.0.1' || fail "web not bound to 127.0.0.1"
echo "$PUBLISH" | grep -q '0.0.0.0' && fail "web bound to 0.0.0.0"
ss -lnt | awk '{print $4}' | grep -Eq "^127\.0\.0\.1:${PORT}\$" || fail "ss missing 127.0.0.1:${PORT}"
# DB must not publish a host port
DB_PORTS=$(docker inspect "$DB_ID" --format '{{json .HostConfig.PortBindings}}')
echo "db_port_bindings=$DB_PORTS"
echo "$DB_PORTS" | grep -qv 'null' && [ "$DB_PORTS" != "null" ] && [ "$DB_PORTS" != "{}" ] && fail "postgres port published: $DB_PORTS"
echo BIND_AND_LIMITS_OK

echo "== 6. restart/persistence with fixture data =="
"${COMPOSE[@]}" restart web >/dev/null
for i in $(seq 1 20); do
  curl -sfS "http://127.0.0.1:${PORT}/api/v1/health" >/dev/null 2>&1 && break
  sleep 1
done
assert_http health_after_restart 200 "http://127.0.0.1:${PORT}/api/v1/health"
COUNT=$("${COMPOSE[@]}" exec -T db psql -U "$R04_DB_OWNER_USER" -d "$R04_DB_NAME" -tAc "SELECT count(*) FROM repositories WHERE github_id=990001")
assert_eq "fixture_persisted_after_restart" "1" "$COUNT"
REPO_BODY=$(curl -sS "http://127.0.0.1:${PORT}/api/v1/repositories")
echo "$REPO_BODY" | grep -q 'smoke/fixture-repo' || fail "API missing fixture after restart"
echo RESTART_OK

echo "== 7. backup/restore with fixture verification =="
"${COMPOSE[@]}" exec -T db sh -c 'export PGPASSWORD="$POSTGRES_PASSWORD"; pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc -f /tmp/smoke.dump && createdb -U "$POSTGRES_USER" smoke_restore && pg_restore -U "$POSTGRES_USER" -d smoke_restore /tmp/smoke.dump'
RESTORE_VER=$("${COMPOSE[@]}" exec -T db psql -U "$R04_DB_OWNER_USER" -d smoke_restore -tAc "select version_num from alembic_version")
assert_eq "restore_schema" "0006" "$RESTORE_VER"
RESTORE_FIXTURE=$("${COMPOSE[@]}" exec -T db psql -U "$R04_DB_OWNER_USER" -d smoke_restore -tAc "SELECT count(*) FROM repositories WHERE github_id=990001")
assert_eq "fixture_in_restore" "1" "$RESTORE_FIXTURE"
echo BACKUP_RESTORE_OK

echo "SMOKE_OK project=$PROJECT"
