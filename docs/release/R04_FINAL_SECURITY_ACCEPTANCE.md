# R04 Final Security Acceptance

**Date:** 2026-12-12  
**Branch:** feat/r04-local-runtime

## Selected images (complete digests)

| Role | Image | Digest |
| --- | --- | --- |
| **Web (selected)** | github-radar:r04-ubuntu | `sha256:8eb81ca54f47540131836bb3d460cc80a30baa28beaecbccfb334fbc1a966a62` |
| Web (Debian comparison) | github-radar:r04-local | `sha256:8dba924f99da…` (local ID) |
| **PostgreSQL 16** | postgres:16-alpine | `sha256:38fc304aa5b136f221507ef048367b45c83eb46f171b72bb944de128966a79d6` |
| Ubuntu base | ubuntu:24.04 | `sha256:168a88cc61bdd95c8f871e3903d4e0a525e340c2b28a70dadd6d1503ecc7c391` |

native_report: **VERIFIED** libpq 180007 (`18.7-1.pgdg24.04+2`), OpenSSL 3.0.13-0ubuntu3.18.

## PostgreSQL Alpine residual (26 HIGH/CRITICAL)

- gosu **1.20** (go **1.24.6**), `/usr/local/bin/gosu`, used once in `docker-entrypoint.sh` for privilege drop + exec.
- gosu upstream 1.20 is latest release (2026-10-25); no newer official Go build.
- Matrix: `alpine-gosu-cve-matrix.json` — **26/26 NOT APPLICABLE**: all in Go packages (crypto/tls, crypto/x509, net/*, encoding/*, html/template, mime, os.Root) that gosu setuid/exec paths **do not invoke**. Not “harmless because gosu” — explicit unused-subsystem rationale.
- Alternative: stay on `postgres:16-bookworm` (130 HIGH/CRIT incl. sqlite/libxml2) — worse. No custom DB image.

## Builder

- Debian `python:3.12.16-slim-bookworm` 16 fixable → **applied** in `install_docker_native.sh` (R04.2). Rebuild: **0 still fixable**.
- Builder-only sqlite/pip findings do not ship in runtime.
- Credential-free build + reviewed toolchain unchanged.

## Final runtime acceptance (Ubuntu + alpine)

| Check | Result |
| --- | --- |
| docker_runtime.py | PASS |
| Compose + migrations 0001–0006 | PASS |
| TLS/SCRAM + role audit | PASS |
| API public/private | 200 / 404 / 405 |
| Restart + persistence | PASS |
| **pg_dump + pg_restore** | **PASS** (restore into radar_restore_test) |
| Resources | web ~89 MiB / db ~53 MiB |

## S1 Security: **PASS**

- Selected Ubuntu runtime: **0 HIGH/CRITICAL**.
- Alpine PG: 26 findings classified NOT APPLICABLE with per-CVE matrix (unused Go subsystems in gosu).
- Builder: fixable resolved; residual dev-only.
- No exceptions, no suppression. Native gates preserved.

**Public Beta: NO-GO.**

## R04.3 addendum (2026-12-12)

- **Ubuntu builder evidence:** `scan-ubuntu-builder-base.json` (ubuntu:24.04 + installer) selected as build base; Debian builder retained for comparison only.
- **Clean-room rehearsal:** `clean-room-rehearsal.log` — migrations 0001–0006, roles.sql, health/ready, API 200/404/405, restart, pg_restore — **PASS**.
- **GHCR workflow:** build-once → scan → native/docker_runtime on exact artifact → publish same image; `expected_sha` validated as 40-hex; env not shell-interpolated; publication gated on `PUBLISH` + reviewed main.
- **Prod compose:** `docker-compose.prod.yml` — pinned digests, no build, 127.0.0.1:18082, required env credentials, readiness `/api/v1/ready`.
- **Init:** `init-alembic.sh` (radar image) + `init-roles.sh` (roles.sql, ON_ERROR_STOP); broken `CREATE ROLE IF NOT EXISTS` script removed.
