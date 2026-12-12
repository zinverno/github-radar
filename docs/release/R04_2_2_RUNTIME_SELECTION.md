# R04.2.2 Final Runtime Selection

**Date:** 2026-12-12  
**Branch:** feat/r04-local-runtime (from fc7705a + selection work)  
**VPS measurements (operator):** 4 vCPU · 7.8 GiB (4.2 free) · 42 GB disk · 18 containers · ports 18000/18080/18081 busy · **private endpoint 127.0.0.1:18082**

---

## 1. Residual review correction

### CVE-2025-69720 (ncurses / infocmp)
- Debian 12: vulnerable; **infocmp/tic present** in prior runtime (verified).
- Ubuntu 24.04: **fixed** in `6.4+20240113-1ubuntu2.1` (we ship `…ubuntu2.2`).
- Runtime minimizer **removes** `infocmp/tic/toe/tabs/tset` on both platforms.

### CVE-2023-2953 (OpenLDAP NPD)
- Debian 12: `libldap-2.5-0` vulnerable; hard Depends of `libpq5`.
- Ubuntu 24.04: **not affected** (`libldap2 2.6.10+dfsg-0ubuntu0.24.04.1`) — [ubuntu CVE](https://ubuntu.com/security/CVE-2023-2953).

### Reconciled disposition totals

| Image | HIGH+CRIT | NOT AFFECTED | VENDOR BACKPORT | AFFECTED UNFIXED | FIXED (available) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Debian runtime (old) | 66 | 60 | 2 | 4 | 0 |
| **Ubuntu runtime (selected)** | **0** | — | — | **0** | — |
| builder (python slim) | 87 | 60 | 2 | 9 | 16 |
| postgres:16-bookworm | 130 | 91 | 9 | 10 | 20 |
| postgres:16-alpine | **26** | 26 (gosu Go stdlib) | 0 | 0 | — |

Full ledgers: `residual-findings-ledger.csv` (R04.2.1) + Ubuntu/alpine scan JSON.

---

## 2. Debian 12 vs Ubuntu 24.04 runtime

| Criterion | Debian 12 | **Ubuntu 24.04 (selected)** |
| --- | --- | --- |
| Native policy | supported | **supported** (BASELINES ubuntu 24.04) |
| libpq | 18.7-1.pgdg12+2 | **18.7-1.pgdg24.04+2** (same pin) |
| OpenSSL | 3.0.22-1~deb12u2 | 3.0.13-0ubuntu3.18 (vendor security) |
| Python | 3.12.16 source/slim | 3.12.3-1ubuntu0.18 system |
| CVE-2023-2953 libldap | AFFECTED | **NOT AFFECTED** |
| CVE-2025-69720 ncurses | infocmp present | **fixed package + infocmp removed** |
| HIGH+CRIT unfixed | 6 (2 backport + 4 affected) | **0** |
| Image size | 229 MB | 240 MB |
| docker_runtime.py | PASS | PASS |
| native_report | VERIFIED 180007 | **VERIFIED 180007** |

**Selection: Ubuntu 24.04** — material security improvement, same native policy, no functionality break in regression.

**Selected image:** `github-radar:r04-ubuntu` ID `8eb81ca54f47` · base `ubuntu:24.04@sha256:168a88cc61bdd95c8f871e3903d4e0a525e340c2b28a70dadd6d1503ecc7c391`

Debian image `8dba924f99da` preserved for comparison.

---

## 3. PostgreSQL 16 image variant

| Variant | HIGH+CRIT | Notes |
| --- | ---: | --- |
| postgres:16-bookworm | 130 | gosu Go stdlib + sqlite + libxml2 + … |
| **postgres:16-alpine** | **26** | all `stdlib` (gosu helper) |
| postgres:16-bookworm-slim / slim | n/a | tags not published |

**Selected: postgres:16-alpine** (official variant, server major 16). Residual 26 = Go stdlib in `gosu` (entrypoint privilege drop; not SQL surface). No custom DB image.

---

## 4. Selected-candidate regression (Ubuntu web + alpine PG, port 18082)

| Check | Result |
| --- | --- |
| native_report | **VERIFIED** 180007 ubuntu 24.04 |
| docker_runtime.py | **PASS** |
| Compose up | healthy |
| Migrations 0001–0006 | **OK** |
| TLS/SCRAM role audit | **OK** (radar_public SELECT-only) |
| health / spa / repos | **200** |
| AI + workspace | **404** (private) |
| POST write | **405** |
| Restart + volume | **OK** |
| pg_dump backup | **OK** (40 KB dump) |
| Resources | web ~89 MiB / 768 MiB · db ~53 MiB |
| npm audits (app) | 0/0 (unchanged) |
| Builder scan | recorded (dev-only; sqlite/pip not in runtime) |

---

## 5. VPS allocation (operator measurements)

| Component | CPU | RAM | Disk |
| --- | --- | --- | --- |
| Web | 1 vCPU | 512 MiB | image 240 MB |
| PostgreSQL 16 | 1.5 vCPU | 1024 MiB | data + 15 GB reserve |
| Collector (default off) | 0.5 vCPU | 256 MiB | < 500 MB |
| Port | **127.0.0.1:18082** (18000/18080/18081 occupied) | | |

Maintain **≥ 15 GB free** disk after deploy.

---

## 6. Decisions

| Question | Answer |
| --- | --- |
| **S1 Security** | **PASS** for selected Ubuntu 24.04 runtime (0 HIGH/CRITICAL) + alpine PG (26 gosu-only, documented) |
| **Private deployment readiness** | **GO** pending operator GHCR publish + Coolify apply (R04.3) |
| Public Beta / deploy now | **NO-GO** |

Native provenance, TLS, SCRAM, public/private gates preserved. No SSH / VPS / GHCR / merge / deploy performed.
