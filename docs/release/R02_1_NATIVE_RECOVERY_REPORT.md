# R02.1 Native Provenance Recovery & Final Acceptance

**Date:** 2026-12-11 (UTC)  
**Branch / worktree:** `fix/r02-security-recovery` @ `/home/zinvernix/projects/github-radar-r02`  
**Baseline:** `origin/main` `435cee961bf73b0a71fa9e84394fa3e850cf4e1c`  
**X1 decision:** **Option A** — review and migrate libpq **18.6 → 18.7**  
**Upstream:** https://www.postgresql.org/docs/18/release-18-7.html (release date 2026-11-12)

**Acceptance decision: GO for integration review.**  
**Public Beta remains NO-GO.** Hosted CI on the new revision is a separate integration gate.

---

## 1. libpq security migration (18.6 → 18.7)

### 1.1 Upstream review (client vs server)

PostgreSQL 18.7 is a security/bugfix release over 18.6. No dump/restore required for 18.x (index REINDEX caveats for server operators do not affect the **client library** used by this app).

**Client-library relevant (libpq / tools):**

| ID | Item | Relevance |
| --- | --- | --- |
| CVE-2026-14661 | Validate all connection options in replication subscriptions and `contrib/dblink` | Connection-option hardening paths used with libpq |
| (no CVE) | Avoid memory leakage in libpq with repeated GSS connections | **Direct libpq client fix** (stability; not a remote exploit in this app’s TLS/SCRAM usage) |
| CVE-2026-16240 | `pg_basebackup` format string | Client tooling, not linked by github-radar runtime |

**Server-side (not in our runtime image, PostgreSQL server major remains 16):** large set of UAF/OOB/RLS/CVE-2026-* fixes (composite types, COPY, portals, PL/Perl, pg_dump/restore, GIN, etc.). These affect a **PostgreSQL 18 server**; the product targets **server major 16**. Client libpq 18.7 remains compatible with server 8.2+.

**Conclusion:** migrating the **client** pin 18.6→18.7 is a maintenance + client hardening update. It does not replace exact pins with open-ended minimums. Server major stays **16**.

### 1.2 Package provenance (signed PGDG)

| Item | Ubuntu 24.04 | Debian 12 |
| --- | --- | --- |
| Package | `libpq5` | `libpq5` |
| Version | **18.7-1.pgdg24.04+2** | **18.7-1.pgdg12+2** |
| Arch | amd64 | amd64 |
| Source | `postgresql-18` | `postgresql-18` |
| Repo | `apt.postgresql.org` `noble-pgdg` (signed InRelease) | `bookworm-pgdg` (signed InRelease) |
| Filename | `pool/main/p/postgresql-18/libpq5_18.7-1.pgdg24.04+2_amd64.deb` | `…pgdg12+2_amd64.deb` |
| SHA-256 (deb) | `c982d16d81c3dacba5b85797af37c5e6b34a73e20ddbbf41a61098276db53a3d` | `1da70ff2dbebd26da6b6a225f65b0d2a9a959dd6cfa7b0119af763c5e8b3a9e0` |
| SHA-512 (Packages index) | `49d90754cd2601a9d56bdcef7f908ef7763fc7193e6f92ceb07f3caf4d2e1a89b9901d3887fb9c46002f4969938a9fed61f3bb4716c07138f9a847c9e891ebaf` | `30a9af6ac627329fbef07cffccd0f1fe7b3071745291b75c689cfdfd864139995e14afdfcacbe26f37a20f37cab09063773592139bf7af9ff6243385558f9172` |
| APT acquisition | **Verified by signature** (`apt-key` PGDG `ACCC4CF8`, `signed-by=`) | same |
| Evidence dir | `docs/release/evidence/libpq/` | same |

Runtime package version recorded by `native_report()`: `18.7-1.pgdg24.04+2` (Ubuntu container).

### 1.3 Loaded library review (positive control)

`native_report()` on Ubuntu 24.04 + PostgreSQL 16.16 + libpq 18.7 — **status VERIFIED** (`docs/release/evidence/native-provenance-ubuntu24-libpq187.json`):

| Object | Package | Path | SHA-256 (file) |
| --- | --- | --- | --- |
| libpq.so.5.18 | libpq5 18.7-1.pgdg24.04+2 | `/usr/lib/x86_64-linux-gnu/libpq.so.5.18` | `c223559f65f0b94f5d16740a3ff567041bd98fc8e61291513fa4833166644eac` |
| libssl.so.3 | libssl3t64 3.0.13-0ubuntu3.18 | `/usr/lib/x86_64-linux-gnu/libssl.so.3` | `4d1e02ad7927d724df5b3d59d6ec4f5a04e871fb74daf01c18d0714e2fafed2f` |
| libcrypto.so.3 | libssl3t64 3.0.13-0ubuntu3.18 | `/usr/lib/x86_64-linux-gnu/libcrypto.so.3` | `2785b623b3867b92d9c996b65b475a2e7ea048fd62155b80db5fbc1ead88b05e` |

- `python_ssl_shared_with_libpq: true`  
- `extra_loaded_openssl: false`  
- `implementation: python` · `psycopg 3.3.6` · `libpq 180007`  
- OpenSSL string matches vendor package major (`OpenSSL 3.0.13…`)  
- `package_file_verified: true` for all three  

**VERIFIED** after pin update: exact match `psycopg.pq.version() == 180007` (not a minimum-version compare).

### 1.4 Pin updates (exact equality preserved)

| Location | Change |
| --- | --- |
| `src/github_radar/native.py` | `psycopg.pq.version() != 180007` |
| `tests/run_postgres.py` | `psycopg.pq.version() == 180007` |
| `tests/unit/test_native_provenance.py` | `report["libpq"] == 180007` |

Preserved fail-closed behavior: unsupported OS, unreviewed packages, bundled `psycopg_binary`, unexpected libraries, loader overrides (`LD_PRELOAD`, `LD_LIBRARY_PATH`, `OPENSSL_*`) all still rejected. Negative controls remain in the unit suite (`test_unreviewed_driver_internals_fail_closed[libpq-170000]`, injection tests, package hash mismatch, unreviewed OS).

**PostgreSQL server major remains 16** (`tests/run_postgres.py` still asserts `postgres --version` startswith `postgres (PostgreSQL) 16.`).

---

## 2. Reproducible native package supply

**Problem:** libpq **18.6** disappeared from active PGDG mirrors (404 on pool URLs). Builds that pin exact `.deb` versions become non-reproducible when vendors rotate the pool.

**Minimal sustainable procedure (no new distribution infra):**

1. **Prefer signed APT metadata**, not arbitrary mirrors:
   - Add official PGDG list with `signed-by=` (`ACCC4CF8`).
   - `apt-get update` and install **exact version** (`libpq5=18.7-1.pgdg24.04+2`).
   - Verify SHA-256 of the installed `.deb` against the signed `Packages` index (`SHA256:` field).
2. **Retain the reviewed artifacts** for the release record (not as an unsigned apt source):
   - Store `libpq5_*.deb`, `Packages` stanza, `InRelease` copy, and `.sha256` under `docs/release/evidence/libpq/`.
   - Record `native_report()` library file SHA-256s after install.
3. **On pin migration:** update exact `18000X` equality checks in the same review as the package evidence (never silent `>=`).
4. **Do not** disable APT signature verification or fetch from unofficial mirrors.
5. **Optional (R04+):** retention snapshot of the exact PGDG package when upstream rotates (operator-controlled archive). Not built in R02.1.

Evidence: `docs/release/evidence/libpq/` (debs, sha256, Packages stanzas, InRelease).

---

## 3. Test-count discrepancy (872 vs 869)

| Baseline | Collect | Source |
| --- | --- | --- |
| R01 (dirty `fix/render-native-provenance`) | **872** unit | `tests/unit` + dirty edits + commit `ae6358e` |
| R02 (clean `origin/main` 435cee9) | **869** unit | `tests/unit` on main |

**Delta = 3 test cases**, present only on the dirty/native-provenance branch, **never on `origin/main`**:

1. `tests/unit/test_native_provenance.py::test_package_lookup_failure_names_only_the_reviewed_package[libssl3]`
2. `tests/unit/test_native_provenance.py::test_package_lookup_failure_names_only_the_reviewed_package[libpq5]`
3. `tests/unit/test_native_provenance.py::test_old_vendor_package_failure_identifies_comparison_without_subprocess_output`

Additional non-counting source deltas (same test IDs): `test_automation.py` (CI Python 3.12.16 vs 3.12.15), `test_deployment_artifact.py` (Render runtime docker vs python).

**Explanation:** R01 counted the dirty worktree; R02 correctly counts main’s 869. Nothing was skipped, xfailed, or deleted to change the count.  
**Evidence:** `docs/release/evidence/test-collection-comparison.json`.

**Re-run on clean Ubuntu 24.04 + valid disposable DSN:** **869 passed / 0 failed** (`docs/release/evidence/ubuntu24-unit-after-pin.log`).

---

## 4. Toolchain consistency

| Location | Policy after R02.1 |
| --- | --- |
| `web/package.json` `engines.npm` | **`^12.2.3`** — does **not** admit 11.21.1 (bundled undici 6.29.0 high) |
| `web/package.json` `packageManager` | `npm@12.2.3` |
| `.github/workflows/ci.yml` | Node **24.24.0**, `npm@12.2.3` (both jobs) |
| `deploy/build.sh` (legacy Docker path) | npm pin **12.2.3** (synced; full Docker remediation remains **R04**) |
| `README.md` | Node 24.24.0 / npm 12.2.3 |
| Bootstrap | Node from nvm official dist + checksum; npm via `npm install -g npm@12.2.3 --ignore-scripts` from that verified Node |

**Bundled dependency review (not only app graph):**

| Toolchain component | Bundled tree | Audit |
| --- | --- | --- |
| Node 24.24.0 | OpenSSL **3.5.10**, undici **7.30.4** | clean |
| npm 12.2.3 | `node_modules/undici` **6.29.1** | **0 vulns** (6.29.0 was high) |
| App npm graph | 0 prod / 0 full | see §5 |

**Inactive legacy paths for R04 sync:** `deploy/build.sh` still pins **uv 0.11.6** and **Python 3.12.13** / **Node v24.14.1** asserts (old Docker image). R02.1 only aligned **npm policy**; full Docker remediation is **R04** per scope.

---

## 5. Final regression matrix (Ubuntu 24.04 + PostgreSQL 16 + libpq 18.7)

Isolated Docker `ubuntu:24.04.5`, packages via signed PGDG, unprivileged `radarqa` for `initdb`/`tests.run_postgres`. PostgreSQL **server major 16**.

| Check | Result | Evidence |
| --- | --- | --- |
| Frozen `uv sync --frozen` | **PASS** | container log |
| `uv audit --locked` | **PASS** 0 / 47 packages | container |
| Full Python unit suite | **PASS 869/869** | `ubuntu24-unit-after-pin.log` |
| `python -m tests.run_postgres` | **PASS** (exit 0) | `ubuntu24-run-postgres-full.log` |
| — includes unit + integration + recovery fixture | yes (runner) | same |
| Alembic upgrade/downgrade & schema drift | **covered** inside `tests.run_postgres` second fixture / integration migration tests | runner exit 0 |
| Native provenance positive | **VERIFIED** JSON | `native-provenance-ubuntu24-libpq187.json` |
| Reject unreviewed libpq / driver / loader overrides | **PASS** (unit: `test_unreviewed_driver_internals_fail_closed`, injection, OS gate) | unit suite green |
| TLS hostname + SCRAM channel binding | **PASS** (`test_connection_security` suite) | unit suite green |
| Deadlines / transaction uncertainty / recovery | **PASS** (unit + integration recovery fixture in runner) | unit + run_postgres |
| Ruff | **PASS** | container |
| mypy strict | **PASS** 159 files | container |
| Frontend lint / typecheck / tests / build | **PASS** (53/53) | local Node 24.24.0 |
| actionlint | **PASS** | workflows |
| `npm audit --omit=dev` | **PASS 0** | final JSON |
| `npm audit` full | **PASS 0** | final JSON |
| Artifact secret scan | **PASS 0 secrets, 0 maps** | `r021-secret-scan.json` |

### Platform-specific skips (explained, not hidden)

| Skip | Count | Reason |
| --- | --- | --- |
| `tests/integration/test_deployment_stack.py` — MAINTAIN privilege | **2** | **MAINTAIN exists in PostgreSQL 17+**; product preserves **server major 16**. Skip is intentional version-scope, not a silent drop. |

No new skip/xfail was added. Historical coverage preserved (869 main unit + full `run_postgres` integration/recovery).

---

## 6. Security gate integrity

| Gate | State |
| --- | --- |
| Exact pins (not `>=`) for libpq / psycopg / sqlalchemy | **preserved** (`180007` equality) |
| Fail-closed native provenance | **preserved** |
| `npm audit` / `--omit=dev` fail on findings | **preserved** |
| `npm ci --ignore-scripts` | **preserved** |
| Vulnerability exceptions | **none** |
| Severity thresholds | **unchanged** |
| Tests deleted/skipped to green | **none** |

---

## 7. R02 acceptance ledger (updated)

| Criterion | R02 (before) | R02.1 (now) |
| --- | --- | --- |
| npm production audit 0 | MET | **MET** |
| npm full audit 0 | MET | **MET** |
| Toolchain without known applicable vulns | MET | **MET** (npm 12.2.3 / undici 6.29.1; engines no longer admit 11.21.1) |
| Python locked audit PASS | MET | **MET** |
| Full regression on supported OS | **NOT MET** | **MET** (869 unit + run_postgres 0 on Ubuntu 24.04 / PG16 / libpq 18.7) |
| Security gates fail-closed | MET | **MET** |
| Original dirty work preserved | MET | **MET** (`ae6358e`, 15 status lines unchanged) |
| Missing tests accounted | — | **MET** (3 cases = dirty-only) |
| libpq 18.7 provenance + security | — | **MET** |

---

## 8. Reviewable diff (`fix/r02-security-recovery`)

```
 .github/workflows/ci.yml             |   8 +-
 README.md                            |   4 +-
 deploy/build.sh                      |   6 +-
 src/github_radar/native.py           |   2 +-
 tests/run_postgres.py                |   2 +-
 tests/unit/test_native_provenance.py |   2 +-
 web/package-lock.json                | 208 ++++++++++++---------
 web/package.json                     |   8 +-
 docs/release/                        | (reports + evidence)
```

Preserved on `fix/render-native-provenance`: HEAD `ae6358e`, 10 modified + untracked Docker/security set + R01 `docs/release/`.

---

## 9. Decision

### GO for **integration review** (not merge, not deploy)

All acceptance criteria are met:

1. libpq **18.7** provenance and security **verified** (upstream client notes + signed PGDG + `native_report` VERIFIED).  
2. Full Python/PostgreSQL regression **passes** on Ubuntu 24.04 / PG **16**.  
3. Missing test cases **accounted for** (dirty-only, not deleted).  
4. npm production/full audits **remain 0**.  
5. Toolchain policy **consistent** (`^12.2.3`, CI, build.sh, README).  
6. Security gates **fail-closed**.  
7. Original dirty worktree **unchanged**.

### NOT authorized

- Public Beta / production launch  
- merge / push / deploy / VPS / production DB / secrets / DNS  
- Docker remediation (R04)  
- Live collection / paid AI  

**Hosted CI on this revision** is the next integration gate (separate from local acceptance).

**Public Beta remains NO-GO** until the later release train (R03–R07) completes product/UX, runtime, data, and launch checklists.

---

## 10. Deliverables index

| Deliverable | Path |
| --- | --- |
| This report | `docs/release/R02_1_NATIVE_RECOVERY_REPORT.md` |
| R02 acceptance ledger (updated) | `docs/release/R02_SECURITY_REPORT.md` §7 |
| Release plan R01–R07 | `docs/release/RELEASE_PLAN.md` |
| Native provenance JSON | `docs/release/evidence/native-provenance-ubuntu24-libpq187.json` |
| Package provenance / checksums | `docs/release/evidence/libpq/` |
| Test collection comparison | `docs/release/evidence/test-collection-comparison.json` |
| Full regression logs | `docs/release/evidence/ubuntu24-*.log` |
| npm audits | `docs/release/evidence/npm-*-final.json` |
| Secret scan | `docs/release/evidence/r021-secret-scan.json` |
| Reviewable diff | `git diff` on `fix/r02-security-recovery` |

---

*End of R02.1. Integration review authorized; Public Beta not authorized.*
