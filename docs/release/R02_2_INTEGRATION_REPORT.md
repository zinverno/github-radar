# R02.2 Integration Acceptance

**Date:** 2026-12-11 (UTC)  
**Scope:** final review, local commit, push of dedicated branch, Draft PR, hosted CI  
**Merge / deployment:** **unauthorized** (not performed)

---

## 1. Pre-commit review

| Check | Result | Evidence |
| --- | --- | --- |
| Complete R02/R02.1 diff vs `origin/main` | **Reviewed** | 8 source files + `docs/release/` (26 files in first commit) |
| `origin/main` unchanged | **VERIFIED** | still `435cee961bf73b0a71fa9e84394fa3e850cf4e1c` after fetch |
| Dirty worktree `ae6358e` preserved | **VERIFIED** | HEAD + 10 M + untracked Docker/security set + lock `4e28d008…` unchanged |
| libpq pins inventory | **Complete after fix** | source `180007`; `install_ci_native.sh` now exact `libpq5=18.7-1.pgdg24.04+2`; collection workflows use same installer |
| Node/npm pins | **Aligned** | CI 24.24.0 / 12.2.3 · `engines ^12.2.3` · `packageManager npm@12.2.3` · `deploy/build.sh` npm 12.2.3 · README |
| Bootstrap execution | **Verified path** | nvm Node 24.24.0 official dist + checksum; `npm install -g npm@12.2.3 --ignore-scripts`; CI `setup-node` + same npm |
| PostgreSQL **16.16** security | **VERIFIED separate from libpq 18.7** | 16.16 is current 16.x security release (same train as 18.7 / 17.12); test server 16.16; **server major remains 16** |
| PostgreSQL 18.7 (client libpq) | **Reviewed** | client-relevant 18.7 items documented in R02.1; pin `180007` |
| Test counts | **Recorded** | unit **869** / 0 fail; `run_postgres` exit 0; **2** skips (MAINTAIN / PG17+) |
| Security gates | **Not weakened** | exact pins, fail-closed native, npm audit fail-on-findings, no exceptions |

**Historical reports** with older version numbers (`docs/PHASE8C_B_MIGRATION_VERIFICATION.md` etc.) were **not rewritten**.

### 1.1 Hosted CI root cause (found and fixed)

| Head | python job | Cause |
| --- | --- | --- |
| `026fafa` | **FAIL** | `install_ci_native.sh` installed unpinned `libpq5` → PGDG **19.x**; `require_implementation()` demands `180007` |
| `e730a1b` | **FAIL** | exact pin required **downgrade**; apt refused without `--allow-downgrades` |
| `c448c27` | **PASS** | `libpq5=18.7-1.pgdg24.04+2` + `--allow-downgrades` + post-install version assert |

No security exception, no gate bypass, no test skip.

---

## 2. Commit hygiene

**Commits on `fix/r02-security-recovery`:**

| SHA | Message |
| --- | --- |
| `026fafa5a68a15e922b9390b2f4b696b4494f50a` | `fix: restore secure dependency and native runtime baselines` |
| `e730a1b27dc7be4d589be7c3bc9b0520b7ff8dcd` | `fix: pin reviewed libpq 18.7 in CI native installer` |
| `c448c27a47cd6fb803d493c4994973bfe06e8d22` | `fix: allow libpq downgrade to reviewed 18.7 on CI runners` |

**Included:** source (`native.py`), tests, workflows, `install_ci_native.sh`, `deploy/build.sh`, lockfiles, README, `docs/release/` reports + evidence manifests (JSON, checksums, Packages stanzas).

**Excluded (intentionally):**

| Item | Reason |
| --- | --- |
| `*.deb` package binaries | package binaries → operator-controlled store; SHA-256 in `PROVENANCE_MANIFEST.json` |
| `Packages.txt` (full PGDG index ~6MB) | unnecessary large index; package stanzas retained |
| `extract/` ar members | temporary extract |
| `*.log` under evidence | gitignored; not required for review (counts in reports) |
| No credentials / DB dumps / caches / venv | checked |

**Secret scan of staged content:** 0 findings (pattern scan of staged diff).  
**Large staged files:** none (numstat threshold check clean).

---

## 3. GitHub integration

| Item | Value |
| --- | --- |
| Branch | `fix/r02-security-recovery` (only this branch pushed) |
| PR | **https://github.com/zinverno/github-radar/pull/8** |
| Draft | **yes** (`isDraft: true`) |
| Base | `main` |
| PR head (accepted) | `c448c27a47cd6fb803d493c4994973bfe06e8d22` |
| Title | `fix: restore secure dependency and native runtime baselines` |

### 3.1 Hosted CI (exact PR head `c448c27`)

| Job | Result | URL |
| --- | --- | --- |
| **python** | **PASS** (3m29s) | https://github.com/zinverno/github-radar/actions/runs/48832128349/job/150149050935 |
| **frontend** | **PASS** (25s) | https://github.com/zinverno/github-radar/actions/runs/48832128349/job/150149050866 |
| **workflows** | **PASS** (22s) | https://github.com/zinverno/github-radar/actions/runs/48832128349/job/150149050358 |
| Workflow run | **success** | https://github.com/zinverno/github-radar/actions/runs/48832128349 |

Earlier failed runs (for audit trail, not bypassed):

- https://github.com/zinverno/github-radar/actions/runs/48831367312 (`026fafa`, python fail — unpinned libpq)
- https://github.com/zinverno/github-radar/actions/runs/48831835265 (`e730a1b`, python fail — apt downgrade)

**All Python, frontend, and workflow checks pass on the current head.** No required check disabled.

---

## 4. Changed-file inventory (final head vs `origin/main`)

| File | Role |
| --- | --- |
| `src/github_radar/native.py` | libpq pin `180007` |
| `tests/run_postgres.py` | libpq pin `180007` |
| `tests/unit/test_native_provenance.py` | assertion `180007` |
| `deploy/install_ci_native.sh` | exact `libpq5=18.7-1.pgdg24.04+2` + allow-downgrades + assert |
| `deploy/build.sh` | npm 12.2.3 (legacy Docker path pin sync) |
| `.github/workflows/ci.yml` | Node 24.24.0 / npm 12.2.3 |
| `web/package.json` | react-router 7.18.7, typescript-eslint 8.75, engines `^12.2.3` |
| `web/package-lock.json` | resolved tree (0 audit findings) |
| `README.md` | operational pins (Node/npm/libpq 18.7) |
| `docs/release/R02_SECURITY_REPORT.md` | R02 report + ledger |
| `docs/release/R02_1_NATIVE_RECOVERY_REPORT.md` | R02.1 report |
| `docs/release/RELEASE_PLAN.md` | R01–R07 plan |
| `docs/release/evidence/**` | audits, native JSON, libpq checksums/Packages/manifest, collection comparison |

Untracked local-only (not committed): `libpq/*.deb`, `Packages.txt`, `extract/` — see `PROVENANCE_MANIFEST.json`.

---

## 5. Exact test counts (local R02.1, Ubuntu 24.04 + PG 16.16 + libpq 18.7)

| Suite | Count | Result |
| --- | --- | --- |
| Python unit | **869** | all passed |
| `tests.run_postgres` (unit + integration + recovery) | exit **0** | passed |
| Skips | **2** | `MAINTAIN` privilege (PG17+); server major 16 |
| Frontend Vitest | **53** | all passed |
| npm prod / full | **0 / 0** | |
| uv audit --locked | **0** / 47 pkgs | |

Hosted CI python job green on `c448c27` (includes native verify + full pytest path).

---

## 6. Remaining blockers (outside merge of this PR)

| ID | Blocker | Stage |
| --- | --- | --- |
| B1 | PRE-BETA-UX-001 / UX port from PR #6 | R03 |
| B2 | Docker image remediation + Debian residual highs | R04 |
| B3 | Public deploy (Coolify primary or Render/Neon) + HTTPS health | R04 |
| B4 | Real-data collection acceptance + data policy | R05 |
| B5 | Backup restore drill | R05 |
| B6 | Release candidate checklist + operator launch sign-off | R06–R07 |
| B7 | PR #7 expired-artifact path | closed/out of scope |

---

## 7. Original worktree preservation

| Item | Value |
| --- | --- |
| Path | `/home/zinvernix/projects/github-radar` |
| HEAD | `ae6358e139acb744139fbde2dfd4b05e6ccc43cb` |
| Status | 10 modified + untracked Docker/security/R01 docs — **unchanged** |
| `web/package-lock.json` | `4e28d008c4df8194e211989f48bce069e607844b3eff6bff505094a75a523f62` |

---

## 8. Decision

### **GO for merge review** (human review of Draft PR #8)

Criteria met:

1. Final pre-commit review complete (incl. pin inventory and PG 16.16 vs libpq 18.7).  
2. Commit hygiene + secret scan clean; binaries/logs excluded with checksum manifests.  
3. Push limited to `fix/r02-security-recovery`.  
4. Draft PR #8 opened with required body sections.  
5. **Hosted CI 3/3 PASS** on PR head `c448c27`.  
6. Security gates remain fail-closed; original dirty worktree preserved.

### NOT authorized / not done

- **Merge** (Draft PR remains Draft)  
- Deploy / VPS / Coolify / Render / Neon / DNS / production DB  
- Live collection / paid AI  
- R03 UX or R04 Docker remediation  
- Release / Public Beta claim  

**Public Beta readiness: NO-GO** (see `RELEASE_PLAN.md` R03–R07).

---

*End of R02.2. Next: human merge review of PR #8, then R03 Product & UX.*

---

## 9. Final integration correction (toolchain consistency)

Independent review accepted the R02.2 head and reported hosted Python/PostgreSQL **1024 passed, 2 skipped** with **hosted native provenance VERIFIED** (consistent with local 869 unit + integration/recovery in `tests.run_postgres`).

One configuration inconsistency remained and was corrected in a focused follow-up (no full security recovery restart):

| Location | Before | After |
| --- | --- | --- |
| `deploy/build.sh` | required `Node v24.14.1` **after** npm bootstrap | require `v24.24.0` **before** npm bootstrap, then npm `12.2.3` |
| `render.yaml` | `NODE_VERSION: 24.14.1` | `24.24.0` (fallback path only; unaccepted deploy) |
| `web/package.json` `engines.node` | `^22.12.0 \|\| >=24.0.0` | **`^24.24.0`** |

Regression: `tests/unit/test_deployment_artifact.py::test_operational_toolchain_pins_are_consistent` asserts reviewed Node/npm across `build.sh`, `render.yaml`, `package.json`/`package-lock.json`, and `ci.yml`, and that Node is checked before npm bootstrap.

| Item | Value |
| --- | --- |
| Correction commit | `b29056a85c027976f62e9f6b2dc9d0b87360ae41` |
| Correction technical head | `b29056a85c027976f62e9f6b2dc9d0b87360ae41` |
| **PR head (merge approval)** | **`fad593ee49d12309a7c9ff220bc791277d391ee7`** |
| Hosted CI (PR head `fad593e`) | **3/3 PASS** — https://github.com/zinverno/github-radar/actions/runs/48836098614 |
| Hosted CI | **3/3 PASS** |
| Run | https://github.com/zinverno/github-radar/actions/runs/48835385627 |
| python | https://github.com/zinverno/github-radar/actions/runs/48835385627/job/150160617929 (3m3s) |
| frontend | https://github.com/zinverno/github-radar/actions/runs/48835385627/job/150160618006 (1m54s) |
| workflows | https://github.com/zinverno/github-radar/actions/runs/48835385627/job/150160617376 (19s) |

**Recorded hosted result (independent review):** Python/PostgreSQL **1024 passed, 2 skipped**; hosted native provenance **VERIFIED**.

### Updated decision

**GO for final human merge approval** of Draft PR #8 at head `fad593ee49d12309a7c9ff220bc791277d391ee7` (CI 3/3 PASS).

Prior decision for merge review remains valid; the toolchain inconsistency is closed. Public Beta remains **NO-GO** (R03–R07). No merge/deploy performed.

