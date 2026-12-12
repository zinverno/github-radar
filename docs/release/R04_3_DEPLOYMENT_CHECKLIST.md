# R04.3 Private Deployment Checklist (not executed)

**Private endpoint:** 127.0.0.1:18082 (18000/18080/18081 occupied)

## Resources (operator measured)
- Web 512 MiB / 1 vCPU
- PG 1024 MiB / 1.5 vCPU
- Collector 256 MiB / 0.5 vCPU, disabled
- Keep ≥ 15 GB free disk (42 GB available)

## Steps (operator, trusted SSH only)

1. Publish image to GHCR **by digest** via `publish-runtime-image.yml` (manual `PUBLISH` + expected SHA).
2. Coolify: create private network; deploy `postgres:16-alpine` by digest; no public 5432.
3. Manual migrate job (owner DSN) → alembic 0001–0006 → roles (reader SELECT-only).
4. Deploy web image by digest; `DEPLOYMENT_MODE=public`; `PUBLIC_ALLOWED_HOSTS` exact; reader DSN TLS verify-full + channel_binding=require.
5. Expose only `127.0.0.1:18082` (SSH tunnel / Coolify private).
6. Verify health `/api/v1/health`, SPA, GET repos; AI/workspace 404; POST 405.
7. Backup: `pg_dump -Fc` to independent storage; test `pg_restore`.
8. Resource limits as above; monitor 24h.

## Rollback
1. Redeploy previous GHCR digest (immutable tags).
2. `pg_restore` last good dump into fresh DB.
3. No schema auto-migrate on web start — rerun manual job if needed.

## Out of scope
DNS, public HTTPS, live collection, paid AI, public Beta.


## R04.3 initialization procedure (reproducible)

1. Generate **production** TLS on the server (`deploy/compose/tls-prod/`) — never reuse rehearsal keys.
2. Set env: `R04_DB_OWNER_*`, `R04_IMAGE_SHA`, `R04_PUBLIC_DATABASE_URL`, `R04_PUBLIC_ALLOWED_HOSTS`.
3. `docker compose -f docker-compose.prod.yml --profile init run --rm migrate` (Alembic 0001–0006, fail closed).
4. `docker compose -f docker-compose.prod.yml --profile init run --rm roles` (deploy/roles.sql, ON_ERROR_STOP).
5. Set `radar_public` password via `\password` (not in argv/files).
6. `docker compose -f docker-compose.prod.yml up -d web` → verify `/api/v1/health` and `/api/v1/ready`.
