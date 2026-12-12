# Coolify Deployment — Draft (R04.2+)

**Status:** DRAFT · not applied to VPS · no Coolify/DNS changes performed in R04.1

## Target

| Item | Value |
| --- | --- |
| VPS | Ubuntu 24.04.5 LTS, 4 vCPU, 7.8 GiB RAM, ~59 GB |
| Platform | Coolify |
| App image | Reviewed GHCR image (publish in R04.2 after acceptance) |
| Database | PostgreSQL **16**, private network only |
| TLS | Coolify edge HTTPS → app `:10000` HTTP; DB TLS verify-full + SCRAM |

## Services

1. **radar-web** — `github-radar` image, `DEPLOYMENT_MODE=public`, `PORT=10000`, `PUBLIC_ALLOWED_HOSTS` exact hosts, `DATABASE_URL` reader (`radar_public`) with `sslmode=verify-full&channel_binding=require`.
2. **radar-db** — PostgreSQL 16, persistent volume, no public port.
3. **radar-collector** (optional profile) — same image, collector role DSN, bounded cron; disabled until R05.

## Coolify checklist (do not execute until R04.2 acceptance)

- [ ] Import GHCR image by digest (not `latest`)
- [ ] Set env from secrets store (never bake into image)
- [ ] Health check path `/api/v1/health`
- [ ] Distinct readiness: `/api/v1/capabilities` (public contract)
- [ ] Resource limits (CPU/memory/PIDs) as in local Compose
- [ ] Backup volume + scheduled `pg_dump -Fc` off-box
- [ ] Confirm public GET/HEAD only; private/AI routes closed
- [ ] Run `python -m github_radar.native` once at deploy smoke
- [ ] Monitor first 24h connection limits (reader 4)

## Security notes

- Credential-free image build (already enforced in `deploy/build.sh`).
- Reader role SELECT-only; no CREATE/TEMP; audit gate in `database_ready`.
- No public PostgreSQL port; DB on internal Coolify network only.
- Keep Render/Neon as inactive fallback documentation only.


## R04.2 additions (2026-12-12)

- Image: `github-radar:r04-local` ID `8dba924f99da` (post security-upgrade rebuild). Publish to GHCR **by digest** after R04.3 acceptance.
- Resource proposal: Web 1 vCPU / 512 MiB · PG16 2 vCPU / 1 GiB · collector 0.5 / 256 MiB · backups off-box 2–3× DB.
- Do not expose PostgreSQL 5432; private Docker network only.
- Rollback: previous GHCR digest + `pg_restore` from independent backup.
- Private rehearsal: SSH tunnel only; no public DNS until R04.3+.
- VPS measured inventory pending operator command pack (`docs/release/R04_2_VPS_AUDIT.md`).


## R04.2.2 selected stack (2026-12-12)

- **Web image:** `github-radar:r04-ubuntu` (Ubuntu 24.04 base `168a88cc…`, libpq 18.7, native VERIFIED) — publish by digest to GHCR in R04.3.
- **Database:** `postgres:16-alpine` (official, major 16) on private network only.
- **Private endpoint:** `127.0.0.1:18082` (18000/18080/18081 occupied on VPS).
- **Resources:** Web 512 MiB / 1 vCPU · PG 1024 MiB / 1.5 vCPU · Collector 256 MiB / 0.5 vCPU (disabled).
- **Disk:** keep ≥ 15 GB free (42 GB available measured).
- Rollback: previous image digest + pg_restore; manual migration only.
