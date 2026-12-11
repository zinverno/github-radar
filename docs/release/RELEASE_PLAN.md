# GitHub Radar — Release Plan (R01–R07)

**Created:** 2026-12-11 (R01) · **Updated:** 2026-12-11 (R02.1 Native Provenance Recovery)  
**Baseline:** `origin/main` `435cee961bf73b0a71fa9e84394fa3e850cf4e1c`  
**Evidence:** [`R01_RECOVERY_REPORT.md`](R01_RECOVERY_REPORT.md) · [`R02_SECURITY_REPORT.md`](R02_SECURITY_REPORT.md) · [`R02_1_NATIVE_RECOVERY_REPORT.md`](R02_1_NATIVE_RECOVERY_REPORT.md)

**Product goal:** GitHub Radar v0.1.0 Public Beta with **real data**, safe to expose.  
**Current gate:** **R02.1 complete — GO for integration review.**  
**Public Beta:** **NO-GO** until R03–R07 exit clean.

Unresolved R02 acceptance items are **not** moved into R03 to declare R02 complete; R02.1 closes them in place.

---

## 0. Release train (agreed stages)

| Stage | Name | Purpose | Status |
| --- | --- | --- | --- |
| **R01** | Recovery Audit | Inventory truth, classify evidence | **ACCEPTED** |
| **R02** | Security Recovery | Isolation, npm/toolchain remediation | **DONE** (frontend/toolchain) |
| **R02.1** | Native Provenance Recovery | libpq 18.7, full OS regression, toolchain policy | **DONE — GO for integration review** |
| **R03** | Product & UX | UX port (PR #6), product polish for beta | not started |
| **R04** | Production Runtime | Docker/Debian image, Coolify/Render deploy path | not started |
| **R05** | Data Intelligence | Real-data collection acceptance, data policy | not started |
| **R06** | Release Candidate | Full checklist, backup, CI on release branch | not started |
| **R07** | Public Launch | Tag `v0.1.0-beta`, enable public endpoint | not started |

Rules carried forward: no vulnerability exceptions; fail-closed security gates; no live production collection or paid AI without operator authorization; no merge/push/deploy from audit agents; hosted CI is a separate integration gate.

---

## 1. R01 — Recovery Audit (ACCEPTED)

Delivered `docs/release/R01_RECOVERY_REPORT.md`. Frozen facts: `origin/main` `435cee9`; dirty `fix/render-native-provenance` preserved; npm prod 2 high / full 11 as of 2026-12-11 before remediation; PR #6 UX = later product stage; PR #7 expired artifact.

---

## 2. R02 — Security Recovery (DONE)

Delivered `docs/release/R02_SECURITY_REPORT.md` + evidence.

- npm production/full audits → **0** (`react-router` 7.18.7, `typescript-eslint` 8.75, `minimatch` 11.0.12, `cross-spawn` 7.1.2, `ws` 8.23.2).
- Toolchain: Node **24.24.0** (OpenSSL 3.5.10), npm **12.2.3** (bundled undici **6.29.1**).
- `test_collection_quality_cli` failure = invalid DSN, **not** Manjaro.
- Residual X1 (libpq 18.6 pin) explicitly deferred to **R02.1**, not to R03.

---

## 3. R02.1 — Native Provenance Recovery (DONE)

Delivered `docs/release/R02_1_NATIVE_RECOVERY_REPORT.md`.

| Item | Outcome |
| --- | --- |
| X1 Option A | libpq **18.6 → 18.7** (`180006` → **`180007`** exact pin) |
| Provenance | Signed PGDG; deb SHA-256s recorded; `native_report()` **VERIFIED** |
| Full regression | Ubuntu 24.04 + PG **16** + libpq 18.7: **869 unit PASS**, `tests.run_postgres` **exit 0** |
| Skips | 2× `MAINTAIN` (PG17+); documented; server major stays 16 |
| 872 vs 869 | 3 cases only on dirty branch — accounted, not deleted |
| Toolchain policy | `engines.npm: ^12.2.3` (excludes 11.21.1); CI/build.sh/README aligned |
| Dirty worktree | Preserved (`ae6358e`) |

**GO for integration review.** Hosted CI on the revision is the next gate.

---

## 4. R03 — Product & UX (next product stage)

| ID | Task | Acceptance |
| --- | --- | --- |
| R3.1 | Port PRE-BETA-UX-001 grid CSS | no overflow at 320 px |
| R3.2 | Filter overflow + typing focus remount | frontend tests |
| R3.3 | EcoGraph a11y (`role="group"`, names) | component tests |
| R3.4 | Decide demo/preview mode fate | documented |
| R3.5 | PR #6 disposition (extract UX / close) | GitHub state |

**Exit R03:** UX checks green on product SPA; still not a deploy.

---

## 5. R04 — Production Runtime

| ID | Task | Acceptance |
| --- | --- | --- |
| R4.1 | Review uncommitted Docker remediation (minimize_runtime, scratch) separately | security review |
| R4.2 | Image build + `tests/docker_runtime.py` + native in image | VERIFIED |
| R4.3 | Debian runtime highs disposition | fix or named risk file |
| R4.4 | Sync legacy `deploy/build.sh` Python/uv/Node pins with reviewed toolchain | consistent pins |
| R4.5 | Deploy primary: **Coolify** (recommended) or Render/Neon | HTTPS `/api/v1/health`, credential-free build |
| R4.6 | PG16 role model + TLS | matches `deploy/roles.sql` |

---

## 6. R05 — Data Intelligence

| ID | Task | Acceptance |
| --- | --- | --- |
| R5.1 | Bounded real discover/enrich/refresh into non-prod | real rows + public read API |
| R5.2 | Data policy review | signed |
| R5.3 | Backup + restore drill | encrypted off-box archive |
| R5.4 | Collection gates stay off until R5.1–R5.3 | workflow status |

---

## 7. R06 — Release Candidate

| ID | Task | Acceptance |
| --- | --- | --- |
| R6.1 | Full matrix on release branch (unit + PG + npm 0/0 + native VERIFIED) | green |
| R6.2 | Hosted CI green (python + frontend + workflows) | green |
| R6.3 | PR #7 closed or rewritten; no expired-artifact publish | GitHub state |
| R6.4 | Operator runbook + rollback | signed |

---

## 8. R07 — Public Launch

**Only if R03–R06 exit clean.**

- [ ] npm prod + full 0 on release commit  
- [ ] Full Python/PG suite green on supported OS  
- [ ] `native_report()` VERIFIED in runtime image  
- [ ] Public HTTPS accepted  
- [ ] Real-data sample + data policy signed  
- [ ] Backup restore drill  
- [ ] CI green  
- [ ] Operator sign-off: “v0.1.0 Public Beta enabled”

Tag: `v0.1.0-beta`. No readiness claim before this checklist.

---

## 9. Immediate next actions (operator)

1. **Integration review** of `fix/r02-security-recovery` (8 files + docs/evidence).  
2. **Hosted CI** on the revision (separate gate).  
3. Keep `fix/render-native-provenance` dirty work for **R04** Docker review — do not discard.  
4. Start **R03** UX port from PR #6.

**Not authorized by this plan:** merge without review, deploy, live collection, paid AI, Public Beta announcement.
