# R03.1 Functional UX Recovery — Report

**Date:** 2026-12-11  
**Worktree:** `feat/r03-product-review` @ `9977a15b7ea112f569ed574b5b6ca2885dba55d5`  
**Baseline preserved:** dirty `fix/render-native-provenance` @ `ae6358e` unchanged  
**Evidence:** `docs/release/R03_1_EVIDENCE/` (`p0-browser-results.json` + 60 unique PNG)

---

## A. PR #6 product UX transfers (only four)

| Fix | Files | Status |
| --- | --- | --- |
| PRE-BETA-UX-001 grid `minmax(min(340px,100%),1fr)` + `.card{min-width:0}` | `web/src/styles.css` | **PASS** |
| Narrow filter overflow (toolbar wrap, input `min-width:0`) | `styles.css` | **PASS** |
| Filter focus/remount (`loading && !data`, `aria-busy`) | `RepositoriesPage`, `TopicsPage`, `DevelopersPage` | **PASS** |
| EcoGraph `role="group"` + full accessible node names | `EcoGraph.tsx` | **PASS** |

**Not ported:** demo data, `web/src/preview/**`, Pages workflows, expired security exceptions.

## B. Document overflow (P0-1/2)

| Screen | Before (R03 audit) | After P0 |
| --- | --- | --- |
| repository detail @320 | 360 > 320 | **320** |
| developer detail @320 | 360 > 320 | **320** |
| repositories @320 | 322 > 320 | **320** |
| All routes @320/390/768/1440 | mixed | **scrollWidth ≤ viewport** |

Method: Playwright `document.documentElement.scrollWidth` vs `innerWidth`; wide tables use `.table-scroll` (internal scroll). **No global `overflow-x:hidden`.** Metrics/evidence tables/controls preserved.

## C. Browser tests (real)

| Check | Result | Evidence |
| --- | --- | --- |
| 60 route×viewport screenshots | 0 overflow | `p0-browser-results.json` |
| Unique SHA-256 per shot | 60 distinct (no false Home duplicates) | same |
| Filter focus: type “Py” then “thon” | focus kept, value `Python`, caret 2 after “Py” | `filter-focus-remount` |
| EcoGraph | `role=group`, stable aria-label, focus visible, 18 nodes, key `0` reset | `ecograph-a11y` |
| Distinct empty/error states | missing-repo / missing-topic / missing-developer / invalid URL different headings | index |

**P0 verdict: PASS** (62 checks, 0 fails) before Signal Field work.

## D. Regression after Signal Field (same worktree)

| Check | Result |
| --- | --- |
| lint / tsc / Vitest 53 | **PASS** |
| npm prod + full audit | **0 / 0** |
| 320/1440 overflow | **PASS** (re-fixed topbar/main width after SF layout) |
| Motion pause / reduced-motion / no external requests | **PASS** (see R03.2) |

## E. Status

| Item | Status |
| --- | --- |
| P0-1..3 + B1 focus | **PASS** |
| Evidence correction (unique states) | **PASS** |
| Stop condition: no mask via overflow-x hidden | **RESPECTED** |

**GO for integration review of R03.1+R03.2 local work.** Public Beta remains **NO-GO**.
