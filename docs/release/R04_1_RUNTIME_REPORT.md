# R04.1 Local Production Runtime — Report

**Date:** 2026-12-12  
**Branch:** `feat/r04-local-runtime` @ `0ad50cc8e25ae4620d0b5f42e69761902fe039a4` (post R03 merge)  
**R03 merge SHA:** `0ad50cc` · PR #9 head `8e267da` · post-merge CI **3/3 PASS** (run `48903892751`)  
**Dirty worktree:** `fix/render-native-provenance` @ `ae6358e` — **preserved**  
**VPS / Coolify / registry:** **not accessed** (local only)

---

## 1. Architecture decision (R04)

| Item | Decision |
| --- | --- |
| Primary target | Operator VPS Ubuntu 24.04.5 + **Coolify** |
| App | Public read-only FastAPI + React (single process) |
| DB | PostgreSQL **16**, private network, TLS verify-full + SCRAM channel binding |
| Collector | Separate bounded process / profile (disabled by default) |
| Delivery | **Reviewed immutable Docker image** (GHCR later; no registry publish here) |
| Fallback | Render/Neon inactive |

## 2. Recovery of prior Docker work

Inspected `fix/render-native-provenance` @ `ae6358e` (not modified): multi-stage Dockerfile, `minimize_runtime.sh`, `tests/docker_runtime.py`, `install_docker_native.sh` (libpq 18.6 pin — **obsolete**), security CSVs.

**Transferred:** architecture, runtime minimizer, docker_runtime checks, provenance pattern.  
**Not copied blindly:** libpq 18.6, Node 24.22.2 pins, expired exceptions.

**Current pins (R02 baseline):** Node **24.24.0**, npm **12.2.3**, uv **0.13.6**, Python **3.12.16**, libpq **18.7** (`180007`).

## 3. Production image

| Item | Value |
| --- | --- |
| Image | `github-radar:r04-local` |
| Digest/ID | `sha256:b9d2f4e09545cc529de64ceaccfb6f549d1f521b2ec9a5cdd38347b820c08b1b` |
| Size | **229 MB** |
| User | `10001:10001` |
| CMD | `python -m github_radar.public_server` |
| Bases | node:24.24.0-bookworm-slim@`115c0283…`, python:3.12.16-slim-bookworm@`44cf1793…`, uv:0.13.6@`af22a52f…` |

**Builder:** credential-free (`deploy/build.sh` refuses env secrets), `uv sync --frozen`, npm `ci --ignore-scripts`, reviewed Node before npm bootstrap.  
**Runtime:** non-root, no node/npm/uv/gcc, sqlite/curses removed, pip/ensurepip removed, package inventory `/usr/share/radar-provenance/packages.tsv`.  
**Native gate in image:** `python -m github_radar.native` → **VERIFIED** (libpq 180007, OpenSSL 3.0.22-1~deb12u2, shared TLS).

### docker_runtime.py (in-image)
`{"runtime_inventory": "PASS", "sqlite_removed": true, "minizip_absent": true, "native_gate": "VERIFIED"}` exit 0.

## 4. Local Compose rehearsal

`docker-compose.yml`: `db` (postgres:16-bookworm, TLS, **no host PG port**), `web` (image, `DEPLOYMENT_MODE=public`, reader DSN TLS verify-full + channel_binding), `migrate`/`collector` profiles disabled.

| Check | Result |
| --- | --- |
| PostgreSQL | **16.16**, healthy, private network |
| Migrations | 0001→0006 on fresh DB |
| Role audit | `radar_public` SELECT-only allowlist; no CREATE/TEMP; no default ACLs |
| Public readiness | `database_ready` **true** (schema 0006 + role audit) |
| `/api/v1/health` | **200** `{"status":"ok"}` |
| SPA `/` | **200** |
| `/api/v1/repositories` | **200** (read) |
| POST write | **405** |
| `/api/v1/ai/status`, workspace | **404** (private routes rejected) |
| Restart + volume | health **200** after restart |
| Backup/restore | `pg_dump -Fc` + restore to `radar_r04_restore` **OK** |
| Resources | web ~77 MiB / 768 MiB limit, 2 PIDs; db ~48 MiB |

**Local-only notes:** disposable passwords (`r04-*-local`); compose TLS key needs owner readable by postgres (entrypoint copies + `chown`); `PUBLIC_ALLOWED_HOSTS` is JSON list.

## 5. Security

| Item | Status |
| --- | --- |
| Fresh Trivy/Grype on host | **NOT AVAILABLE** (`trivy` not installed) — **BLOCKED** for formal scan report |
| In-image package inventory | `packages.tsv` + `apt-policy.txt` recorded |
| Vendor pins | libpq 18.7 (PGDG signed, SHA-256 checked), libssl3/openssl `3.0.22-1~deb12u2` |
| Scanner false positives | Historical zlib minizip note retained in `docker_runtime.py` (binary lacks vulnerable API) |
| Vulnerability exceptions | **none** |
| Credentials in image | **none** (build refuses) |

**Note:** Historical 27 Debian highs from `RENDER_SECURITY_REMEDIATION.md` were **not** carried forward as current truth; image package list is the source for a future scan.

## 6. Regression

- Frontend Vitest **62/62** on R04 branch  
- Hosted CI on `0ad50cc` (merged R03) python/frontend/workflows **PASS**  
- Full PG suite not re-run inside image (covered on Ubuntu R02.1 + CI); image native gate **VERIFIED**

## 7. Deliverables

| Item | Path |
| --- | --- |
| Dockerfile | `Dockerfile` |
| Compose | `docker-compose.yml`, `deploy/compose/` |
| Native installer | `deploy/install_docker_native.sh` |
| Runtime checks | `tests/docker_runtime.py` |
| Provenance | `docs/release/R04_1_EVIDENCE/image-provenance.json` |
| Coolify draft | `docs/COOLIFY_DEPLOYMENT.md` |
| This report | `docs/release/R04_1_RUNTIME_REPORT.md` |

## 8. Remaining blockers

| ID | Blocker | Next |
| --- | --- | --- |
| S1 | Formal image CVE scan tool missing locally | Install Trivy/Grype in R04.2 or CI |
| S2 | Historical Debian highs need re-scan against new package set | After S1 |
| O1 | GHCR publication + Coolify VPS | **R04.2** (separate acceptance) |
| O2 | Collector production profile hardening | R04.2+ |

## 9. Decision

**GO for R04.2 VPS Audit** (local runtime acceptance complete).  
**NO-GO for registry publication / VPS deploy** until separate acceptance.  
**Public Beta remains NO-GO.**
