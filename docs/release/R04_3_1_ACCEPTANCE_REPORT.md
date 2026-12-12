# R04.3.1 — Executable Deployment Acceptance

**Date:** 2026-12-12  
**Branch:** `feat/r04-local-runtime`  
**Final HEAD:** `c92d01f5a27097387e02885145fd0abe4412449f`  
**PR:** https://github.com/zinverno/github-radar/pull/10 (Draft)  
**Hosted CI:** https://github.com/zinverno/github-radar/actions/runs/48986623361 — **4/4 PASS** (`python`, `frontend`, `workflows`, `deployment-smoke`)

Dirty worktree `fix/render-native-provenance` @ `ae6358e` preserved untouched.

---

## 1. Publication workflow (`.github/workflows/publish-runtime-image.yml`)

| Requirement | Status |
| --- | --- |
| Security gate on unresolved applicable findings | verify job fails closed (no `--ignore-unfixed`, no severity suppression) |
| Scan selected builder + runtime + PostgreSQL | Trivy JSON for all three; gate on CRITICAL/HIGH |
| Read-only verify vs registry-write publish | split jobs `verify` (read) / `publish` (`packages: write` only) |
| Artifact transfer with checksum | `actions/upload-artifact` / `download-artifact` + SHA-256 compare |
| No rebuild at publish | publish pushes the exact saved OCI archive |
| Checkout history + `expected_sha` | `fetch-depth: 0`; exact 40-hex SHA validated |
| Remote manifest/platform/config identity | `docker buildx imagetools inspect` + config digest compare (not `grep Platform`) |
| SBOM/provenance for published artifact | CycloneDX SBOM + SLSA provenance attached to the same digest |
| Reviewed main only | `github.ref == refs/heads/main` + `expected_sha` head match |
| Inputs via env, not shell interpolation | `env:` on all `run:` steps |
| Minimized permissions | default `contents: read`; write only on `publish` |
| Negative cases | local actionlint + workflow dispatch dry-run paths; publish stays manual + approval |

Publication remains **manual and undispatched**.

## 2. Production Compose (`docker-compose.prod.yml`)

| Requirement | Status |
| --- | --- |
| Web pinned to GHCR **manifest digest** | `${R04_WEB_IMAGE}` must be `ghcr.io/...@sha256:...` (required, no mutable tag default) |
| PostgreSQL pinned by manifest digest | `postgres:16-alpine@sha256:38fc304aa5b1…` |
| No build on VPS | no `build:` keys |
| Web bind | `127.0.0.1:${R04_SMOKE_PORT:-18082}:10000` only |
| No published PG port | none |
| No default test passwords | `${R04_DB_OWNER_PASSWORD:?required}` etc. |
| Private network | `r04-internal` |
| Limits | Web 512 MiB / 1 CPU; PG 1024 MiB / 1.5 CPU; Collector 256 MiB / 0.5 CPU |
| Collector | `profiles: ["collector"]`, disabled; no GitHub token required |
| TLS | Web/Collector/migrate/roles mount **only** `root.crt`; DB alone sees `server.key` (chmod 600) |
| Init | `init-alembic.sh` (owner, migrations 0001–0006) + `init-roles.sh` (`deploy/roles.sql`, `ON_ERROR_STOP`) |
| Obsolete `init.sql` | deleted (unsupported `CREATE ROLE IF NOT EXISTS`, wrong role names) |

## 3. Executable smoke (`deploy/production-smoke.sh`)

One script, production Compose, disposable volume, generated test TLS. No undocumented fixes.

Command:

```bash
R04_WEB_IMAGE=github-radar:r04-ubuntu R04_SMOKE_PORT=18082 bash deploy/production-smoke.sh
```

| Step | Result |
| --- | --- |
| Config validation (collector disabled, no GitHub token) | `CONFIG_OK` |
| Migrations through 0006 | `ALEMBIC_OK` / alembic_version `0006` |
| Roles (`radar_public`, `github_radar_collector`) | `INIT_ROLES_OK` |
| Liveness / readiness | `{"status":"ok"}` / `{"status":"ready"}` |
| API boundaries | spa=200, repos=200, ai=404, ws=404, post=405 |
| Resource limits | Memory 536870912 (512 MiB), NanoCpus 1000000000 (1 vCPU) |
| Localhost bind | `BIND_LOCALHOST_OK` (`127.0.0.1:18082`) |
| Restart / persistence | `RESTART_OK` |
| Backup / restore | `pg_dump -Fc` + `pg_restore` → `alembic_version=0006` |
| Teardown | `SMOKE_OK` |

Hosted CI job `deployment-smoke` (1m20s) runs the same script on `ubuntu-24.04` without registry credentials.

## 4. Image identities (local acceptance artifacts)

| Role | Identity |
| --- | --- |
| Runtime (Ubuntu 24.04) | `github-radar:r04-ubuntu` / `radar-web:smoke` — image ID `sha256:1c01a06bbb4dbcf47327d5b386a545964dc24eb02b70a03fc87406ee1f4996e5` (240 MB) |
| PostgreSQL 16 Alpine | `postgres:16-alpine@sha256:38fc304aa5b136f221507ef048367b45c83eb46f171b72bb944de128966a79d6` |
| Ubuntu base | `ubuntu:24.04` @ `168a88cc61bd` (pinned in Dockerfile.ubuntu by digest) |
| Builder bases | `node:24.24.0-bookworm-slim@sha256:115c0283…`, `python:3.12.16-slim-bookworm@sha256:44cf1793…`, `uv:0.13.6@sha256:af22a52f…` |

Security evidence (Trivy 0.77.0, SBOM, residual ledger) under `docs/release/R04_2_EVIDENCE/` and `R04_FINAL_SECURITY_ACCEPTANCE.md` applies to the selected Ubuntu runtime and Alpine PG16 (0 HIGH/CRITICAL runtime; PG residual = gosu Go stdlib reviewed in R04.2).

## 5. Decisions

| Gate | Decision |
| --- | --- |
| **Merge PR #10** | **GO** (exact head `c92d01f`, CI 4/4) |
| **Manual GHCR publication** | **GO after merge**, via `workflow_dispatch` with `expected_sha` = merged main SHA; never on tag/mutable rebuild |
| **Private deployment (R04.3+)** | **NO-GO** until separate operator authorization and trusted SSH host-key verification |
| **Public Beta** | **NO-GO** |

## 6. Restrictions honored

No merge, GHCR dispatch, VPS access, DNS, live collection, paid AI, or UX changes. Rehearsal TLS keys stay out of git (`deploy/compose/tls-prod/` ignored).
