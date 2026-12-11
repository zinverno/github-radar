# R02 Security Recovery Report

**Date:** 2026-12-11 (UTC)  
**Operator decision input:** R01 ACCEPTED · GO for R02 · NO-GO for Public Beta  
**Baseline:** `origin/main` `435cee961bf73b0a71fa9e84394fa3e850cf4e1c`  
**Worktree:** `/home/zinvernix/projects/github-radar-r02`  
**Branch:** `fix/r02-security-recovery` (from `origin/main`)  
**Source dirty branch (preserved):** `fix/render-native-provenance` @ `ae6358e139acb744139fbde2dfd4b05e6ccc43cb`

**R02 → R03 decision: NO-GO** (see §8).  
npm application audits are green; **full Python regression on a supported OS cannot pass** because the hard-pinned libpq `18.6` (`psycopg.pq.version() == 180006`) is no longer available in signed APT repositories. Honest BLOCKED with a concrete next action in §7.

---

## 1. Isolation and reproducible baseline

### 1.1 Source dirty worktree — preserved

| Item | Before R02 | After R02 |
| --- | --- | --- |
| Path | `/home/zinvernix/projects/github-radar` | unchanged |
| Branch / HEAD | `fix/render-native-provenance` / `ae6358e139acb744139fbde2dfd4b05e6ccc43cb` | **identical** |
| Modified files | 10 (`.dockerignore`, `ci.yml`, `Dockerfile`, `README.md`, `deploy/build.sh`, `PUBLIC_DEPLOYMENT.md`, `RENDER_DOCKER_VERIFICATION.md`, `test_automation.py`, `web/package-lock.json`, `web/package.json`) | **identical list** |
| Untracked (product) | `deploy/minimize_runtime.sh`, `docs/RENDER_SECURITY_REMEDIATION.md`, `docs/security/`, `tests/docker_runtime.py` | **preserved** |
| Untracked (R01 docs) | `docs/release/` (R01 reports) | **preserved** |
| Lockfile SHA-256 (dirty tree) | `web/package-lock.json` `4e28d008c4df8194e211989f48bce069e607844b3eff6bff505094a75a523f62` | **unchanged** |

**VERIFIED:** no reset/checkout/stash mutation of `fix/render-native-provenance`. Docker remediation was **not** copied into R02.

### 1.2 R02 worktree

| Item | Value | Evidence |
| --- | --- | --- |
| Create | `git worktree add … -b fix/r02-security-recovery origin/main` | worktree at `435cee9` |
| Baseline lock SHA-256 | `web/package-lock.json` `db1cb039baaa35eb39a4ad746d3205006ef5a4f5b5e436ebd823ee9bd136c342` | clean main |
| Baseline `uv.lock` | `9b312e772fb5da349db9a727952cef1e06a4af8ac13b794aebe3762d7710870d` | unchanged in R02 |
| Final `web/package-lock.json` | `89c0904879d701a9f8c5b5a6f9a629dd98ceb3b065324eb902b0cb6211937656` | see §2 |
| Final `web/package.json` | `5bae56ac248782f54e330e459d95f4c50681ad5674b490efd1ddbba106ac7a8e` | see §2 |
| Reviewable diff | **3 files**: `web/package.json`, `web/package-lock.json`, `.github/workflows/ci.yml` | `git diff --stat` in worktree |

### 1.3 Clean-main npm audits (before remediation)

| Audit | Exit | Totals | Artifact |
| --- | --- | --- | --- |
| `npm audit --omit=dev` | **1** | 2 high (`react-router` GHSA-2rq8-3rm6-2w8f, GHSA-qhgm-jj2j-75wj) | `docs/release/evidence/npm-prod-audit-main-before.json` |
| `npm audit` full | **1** | 11 = 1 critical `cross-spawn`, 3 high (`react-router`×2, `ws`), 7 moderate `minimatch`/typescript-eslint | `docs/release/evidence/npm-full-audit-main-before.json` |

**VERIFIED:** clean `origin/main` matches the R01 dirty-tree finding set (prod 2 high / full 11). R01 was not an artifact of the dirty Docker branch.

---

## 2. Dependency remediation (inventory)

Method: minimal supported updates only. No `audit fix --force`. No overrides. No vulnerability exceptions. No severity-threshold changes. `npm ci --ignore-scripts` retained. Strict `npm audit` gates retained.

| # | Package | From | To | Rationale | Advisories cleared |
| --- | --- | --- | --- | --- | --- |
| 1 | `react-router-dom` (prod) | 7.18.4 | **7.18.7** | Minimal patch in 7.18.x; first fixed in 7.18.5 | GHSA-2rq8-3rm6-2w8f, GHSA-qhgm-jj2j-75wj |
| 2 | `react-router` (transitive) | 7.18.4 | **7.18.7** | via parent range | same |
| 3 | `typescript-eslint` (dev) | 8.71.1 (`^8.15.0`) | **8.75.0** | Pulls `minimatch@^11.0.1`; still supports eslint 9 (no eslint 10 major) | GHSA-g3hv-75wg-m249, GHSA-c859-jr93-m5j4 |
| 4 | `minimatch` (under `@typescript-eslint/typescript-estree`) | 10.2.6 | **11.0.12** | ≥11.0.8 required for GHSA-c859-jr93-m5j4 (`<=11.0.7`) | both minimatch GHSAs |
| 5 | `cross-spawn` (dev, eslint) | 7.0.6 | **7.1.2** | Fixed in ≥7.1.1; stayed on 7.x | GHSA-ghv9-86vm-4v8m, GHSA-m6qr-m48x-3xhh, GHSA-w3gc-668g-rf8f |
| 6 | `ws` (dev, jsdom) | 8.22.0 | **8.23.2** | Fixed in ≥8.23.0; jsdom range `^8.18.0` | GHSA-37g9-w4hg-h9qr |
| 7 | `engines.npm` / `packageManager` | `>=11.11.0 <12` / `npm@11.11.0` | `>=11.21.1 <13` / **`npm@12.2.3`** | npm 11.21.1 still ships bundled **undici 6.29.0 (high)**; npm 12.2.3 ships **undici 6.29.1 (0 findings)** | GHSA-4qv8-2p9j-2685, GHSA-xjj6-f33q-929c, GHSA-2m5v-pch6-74hx, GHSA-qrxm-fqhp-jwvm, GHSA-9fm3-97px-rjf6 |
| 8 | CI Node pin | 24.14.1 / 22 | **24.24.0** | Host/runtime OpenSSL **3.5.10** (24.14.1 embeds 3.5.5, held vulnerable in prior review) | toolchain |
| 9 | CI npm pin | 11.11.0 | **12.2.3** | match #7 | toolchain |

**Not changed (explicitly):** `uv.lock` / Python pins (`psycopg==3.3.6`, `sqlalchemy==2.0.54`) — `uv audit --locked` clean. ESLint stayed on 9.x (EOL maintenance note, **0** current advisory findings in tree after minimatch fix). No Docker remediation copied.

### 2.1 Final npm audits (after remediation)

| Audit | Exit | Totals | Artifact |
| --- | --- | --- | --- |
| `npm audit --omit=dev` | **0** | 0 | `docs/release/evidence/npm-prod-audit-final.json` |
| `npm audit` full | **0** | 0 | `docs/release/evidence/npm-full-audit-final.json` |

**VERIFIED:** npm production audit **0 findings** · npm full audit **0 findings** on `fix/r02-security-recovery`.

---

## 3. Toolchain audit (Node / npm / undici)

| Component | Version | Finding | Status |
| --- | --- | --- | --- |
| Node (selected) | **24.24.0** | OpenSSL **3.5.10**, bundled undici **7.30.4** (0 vulns) | **VERIFIED** |
| Node (prior host default) | 24.14.1 | OpenSSL 3.5.5 | **superseded** (not used for R02 acceptance) |
| npm (selected) | **12.2.3** | bundled `node_modules/undici` **6.29.1** | **VERIFIED 0 vulns** (isolated `npm audit` of undici@6.29.1) |
| npm 11.21.1 | 11.21.1 | bundled undici **6.29.0** — 1 high / 5 GHSAs | **FAILED toolchain** — rejected |
| undici 6.29.0 | 6.29.0 | range `4.0.0–6.29.0` vulnerable | **FAILED** |
| undici 6.29.2 / 6.29.1 | 6.29.1+ | outside advisory range | **VERIFIED 0** |
| uv (host) | 0.11.6 / container 0.13.14 | `uv audit --locked` clean either way | **VERIFIED** |
| ESLint 9.39.5 | 9.39.5 | upstream EOL 2026-08-06; **no residual npm audit findings** after minimatch/cross-spawn updates | **NOTED** (maintenance risk, not an unpatched advisory) |

**VERIFIED:** chosen toolchain (Node 24.24.0 + npm 12.2.3) has **no known unpatched applicable vulnerabilities** in npm-audited trees.  
**FAILED (historical):** npm 11.21.1 / 11.11.0 toolchain was not safe; replaced.

---

## 4. Python and native regression

### 4.1 Python dependency audit

| Check | Result | Evidence |
| --- | --- | --- |
| `uv sync --frozen` (host + Ubuntu 24.04) | PASS | lockfile intact |
| `uv audit --locked` | **PASS — 0 vulnerabilities, 47 packages** | host 2026-12-11; Ubuntu container same |
| `psycopg` / `sqlalchemy` | 3.3.6 / 2.0.54 | frozen |

### 4.2 Lint / types

| Check | Host (Manjaro) | Ubuntu 24.04 container |
| --- | --- | --- |
| `ruff check src tests migrations` | PASS | PASS |
| `mypy` strict (159–161 files) | PASS | PASS |

### 4.3 Unit tests — R01’s 20 failures, resolved classification

| Run | Passed | Failed | Notes |
| --- | --- | --- | --- |
| Manjaro, no DSN (R01) | 852 | 20 | included `test_collection_quality_cli` |
| Manjaro, valid `DATABASE_URL=postgresql+psycopg://…` | **850** | **19** | quality CLI **PASS** |
| Ubuntu 24.04 container + PG16 + valid DSN | **850** | **19** | quality CLI **PASS** (10/10 file) |

**`test_collection_quality_cli.py::test_database_error_is_nonzero_and_redacted` — RESOLVED (not Manjaro):**

- **Root cause:** invalid/missing `DATABASE_URL` scheme in the host environment caused `Settings` validation to fail with Typer exit **2** before the `make_engine` monkeypatch ran.
- **Evidence:** with `DATABASE_URL=postgresql+psycopg://u:p@localhost:5432/radar` and no `.env`, test **PASSES** on Manjaro and on Ubuntu 24.04.
- **Conclusion:** environment/DSN issue, **not** a product regression and **not** attributable to Manjaro. Test was **not** modified; no skip/xfail added.

**Remaining 19 failures — single root cause (support matrix):**

All 19 die in `github_radar.native.require_implementation()` / `native_report()`:

```text
require_implementation(): psycopg.pq.version() != 180006
  → ValueError: Unreviewed PostgreSQL driver; install the frozen dependencies
```
or, on Manjaro, additionally `Native provenance requires reviewed Debian 12 or Ubuntu 24.04 packages` / missing `dpkg`.

| Group | Count | Fail-closed check |
| --- | --- | --- |
| `test_native_provenance.py` | 11 | OS baseline + libpq 18.6 + OpenSSL linkage |
| `test_connection_security.py` | 6 | native gate before deadline validation |
| `test_automation.py` TLS | 1 | native gate |
| `test_alembic_env.py` online migration | 1 | `make_engine` → `require_reviewed_driver` → native gate |

**No tests were skipped, xfailed, or edited to force green.**

### 4.4 Native provenance / libpq pin — BLOCKED

| Requirement | Needed | Available in signed APT (2026-12-11) | Status |
| --- | --- | --- | --- |
| `psycopg.pq.version()` | **180006** (libpq **18.6**) | **gone** — PGDG pool has only 18.7 / 19.0; Ubuntu archive 16.16 | **BLOCKED** |
| Ubuntu OpenSSL | `libssl3t64` ≥ `3.0.13-0ubuntu3.16` | `3.0.13-0ubuntu3.18` installed | OK vs baseline regex |
| Debian OpenSSL | `libssl3` ≥ `3.0.22-1~deb12u2` | available on bookworm | not fully exercised (libpq pin first) |
| Container observed | `psycopg.pq.version()` = **180007** with `libpq5=18.7-1.pgdg24.04+2` | pin mismatch | **BLOCKED** |

**Evidence:** `http://apt.postgresql.org/.../pool/main/p/postgresql-18/` lists `libpq5_18.7-*` and `libpq5_19.0-*` only; `libpq5_18.6-1.pgdg12+2` and `…pgdg24.04+1` return **404**. Dockerfile-era pin `18.6-1.pgdg12+2` cannot be reproduced from current mirrors.

**Not done (by design):** did not raise `180006` → `180007` in source. That is a **security pin change** requiring operator acceptance of libpq 18.7 vs 18.6.

### 4.5 PostgreSQL integration (`tests.run_postgres`)

| Item | Result |
| --- | --- |
| Collected (historical) | 157 integration / ~155 PG subset |
| Runner | requires `postgres --version` **16.x** and libpq **180006** |
| Ubuntu 24.04 container | PostgreSQL **16.16** installed; runner **fails first** on `psycopg.pq.version() == 180006` |
| Status | **BLOCKED** on §4.4 |

### 4.6 Positive/negative native controls

| Control | Result |
| --- | --- |
| Fail-closed on non-reviewed OS (Manjaro) | **VERIFIED** (explicit ValueError) |
| Fail-closed on unreviewed libpq version | **VERIFIED** (180007 rejected) |
| Injection tests (`LD_PRELOAD` / `LD_LIBRARY_PATH`) | **NOT TESTED** past the version gate |
| Full native_report JSON on reviewed stack | **BLOCKED** |

---

## 5. Regression and security acceptance matrix

| Check | Result | Exit / evidence |
| --- | --- | --- |
| Frozen installs (`uv sync --frozen`, `npm ci --ignore-scripts`) | **VERIFIED** | clean lockfiles |
| Ruff | **VERIFIED PASS** | 0 issues |
| mypy strict | **VERIFIED PASS** | 0 issues |
| Full pytest incl. PostgreSQL | **BLOCKED** | libpq 18.6 unobtainable (§4.4–4.5) |
| Unit pytest on Ubuntu 24.04 | **PARTIAL** 850/869 | 19 native-pin failures |
| Native provenance positive/negative | **PARTIAL** | fail-closed verified; full report blocked |
| Frontend lint | **VERIFIED PASS** | `eslint .` |
| Frontend typecheck | **VERIFIED PASS** | `tsc --noEmit` |
| Frontend tests | **VERIFIED PASS** | 53/53 |
| Frontend production build | **VERIFIED PASS** | `vite build` (Node 24.24.0) |
| actionlint | **VERIFIED PASS** | `actionlint` 1.7.7, 0 findings on `ci.yml`, `collection-*.yml` |
| `uv audit --locked` | **VERIFIED PASS** | 0 |
| `npm audit --omit=dev` | **VERIFIED PASS** | 0 |
| `npm audit` full | **VERIFIED PASS** | 0 |
| Node/npm toolchain audit | **VERIFIED** (selected pins) | §3 |
| Secret scan production artifacts | **VERIFIED PASS** | `docs/release/evidence/r02-secret-scan.json` — 3 files (`index.html`, CSS, JS), **0** secret patterns, **0** source maps |

### Frontend secret scan summary

| File | SHA-256 | Secrets |
| --- | --- | --- |
| `assets/index-CnzigpOR.js` | `160c4ca12b14104265f723e7bc5e77c1b2acde38d3d46da351d3e488997ffea7` | none |
| `assets/index-DrLAsq7Q.css` | `e307f1be95ec5e00f5aef63c557ada1fb225195dfd3accc2a08b633ecd386a01` | none |
| `index.html` | `50fe821aff5da6cb558cb4dd50b4bf21378794cbefc7ba01d8738904f9e06a05` | none |

---

## 6. Security gate integrity

| Gate | State |
| --- | --- |
| `npm audit` / `npm audit --omit=dev` fail on findings | **unchanged, still fail-closed** |
| `npm ci --ignore-scripts` | **preserved** |
| Native provenance fail-closed | **preserved** (not weakened) |
| Vulnerability exceptions | **none created, none enabled** |
| Test skips / xfails | **none added** |
| Severity thresholds | **unchanged** |

---

## 7. BLOCKED items and next actions

| ID | Blocker | Next action (concrete) |
| --- | --- | --- |
| **X1** | libpq **18.6** (`180006`) not in signed APT (PGDG/Ubuntu) | Operator decision: (A) re-pin to **libpq 18.7** (`180007`) after reviewing 18.6→18.7 changelog/security, then re-run full suite; or (B) restore `libpq5_18.6-*.deb` from a trusted archive **with recorded SHA-256** matching the reviewed provenance procedure. |
| **X2** | Full pytest incl. PostgreSQL integration | Blocked on **X1**; then `python -m tests.run_postgres` on Ubuntu 24.04 or Debian 12 with PostgreSQL 16. |
| **X3** | Native `native_report()` positive control | Blocked on **X1**. |
| **X4** | ESLint 9 EOL (maintenance, not advisory) | Optional R03+: evaluate ESLint 10 major with full lint regression; **not** required for 0-finding audits. |

---

## 8. Exit criteria vs GO/NO-GO for R03

| R02 exit criterion | Status |
| --- | --- |
| npm production audit: 0 findings | **MET** |
| npm full audit: 0 findings | **MET** |
| No known applicable unpatched vulns in chosen toolchain | **MET** (Node 24.24.0 / npm 12.2.3 / undici 6.29.1) |
| Python locked audit PASS | **MET** |
| Full regression on supported OS PASS | **NOT MET** — blocked on X1 (libpq 18.6) |
| No security-gate weakenings | **MET** |
| Unfinished source work preserved | **MET** |

### Decision

**NO-GO for R03.**

R02 successfully restored a **clean dependency posture for application npm** and proved that R01’s `collection_quality_cli` failure was environmental. It did **not** satisfy the mandatory full Python/PostgreSQL regression on a supported OS because the **libpq 18.6 security pin cannot be installed from current signed repositories**. Declaring GO would overstate readiness.

**Minimum to flip to GO for R03:**

1. Resolve **X1** (re-pin to 18.7 with operator security acceptance **or** recover verified 18.6 package).  
2. Re-run unit + `tests.run_postgres` to **0 failures** on Ubuntu 24.04 or Debian 12.  
3. Capture `native_report()` JSON as VERIFIED.  
4. Keep npm audits at 0 on the same commit.

This is **not** a Public Beta declaration.

---


## 7b. R02.1 acceptance ledger update (2026-12-11)

| Criterion | R02 | R02.1 |
| --- | --- | --- |
| npm prod/full 0 | MET | **MET** |
| Toolchain clean | MET | **MET** (engines `^12.2.3`) |
| Python locked audit | MET | **MET** |
| Full OS regression | NOT MET | **MET** (libpq 18.7 pin `180007`; 869 + run_postgres 0) |
| Gates fail-closed | MET | **MET** |
| Dirty work preserved | MET | **MET** |
| Missing tests (872/869) | — | **MET** (3 dirty-only) |
| libpq 18.7 provenance | — | **MET** |

X1 closed in [`R02_1_NATIVE_RECOVERY_REPORT.md`](R02_1_NATIVE_RECOVERY_REPORT.md). **GO for integration review**; Public Beta remains NO-GO.

## 9. Deliverables index

| Deliverable | Location |
| --- | --- |
| This report | `docs/release/R02_SECURITY_REPORT.md` |
| Release plan R01–R07 | `docs/release/RELEASE_PLAN.md` |
| npm audits before | `docs/release/evidence/npm-prod-audit-main-before.json`, `npm-full-audit-main-before.json` |
| npm audits final | `docs/release/evidence/npm-prod-audit-final.json`, `npm-full-audit-final.json` |
| Secret scan | `docs/release/evidence/r02-secret-scan.json` |
| Lock hashes | `docs/release/evidence/lockfile-hashes-final.txt` |
| Ubuntu suite log | `docs/release/evidence/ubuntu24-unit-suite.log` (and `/tmp/r02-ubuntu-*.log` session logs) |
| Reviewable diff | `fix/r02-security-recovery`: `web/package.json`, `web/package-lock.json`, `.github/workflows/ci.yml` |
| Dirty worktree proof | §1.1 — HEAD `ae6358e…` + 10 M + untracked set unchanged |

---

*End of R02. Integration and Public Beta remain unauthorized.*
