# R03 UX Plan — Product & UX hardening

**Companion:** [`R03_PRODUCT_AUDIT.md`](R03_PRODUCT_AUDIT.md) · **Visual:** [`R03_VISUAL_REVIEW.zip`](R03_VISUAL_REVIEW.zip)  
**Base:** `9977a15` (accepted main) · **Branch:** `feat/r03-product-review`  
**Rule:** implementation only after separate acceptance. No full redesign. No speculative features.

---

## Principles

1. Fix **broken responsive/a11y** before polish (P0 → P1 → P2).  
2. Port only **product-relevant** PR #6 UX fixes; never the static demo or Pages/security-exception bundle.  
3. Preserve analytics semantics (momentum, confidence, missing ≠ zero).  
4. Keep public/private boundaries and security gates untouched.

---

## Status after R03.1 implementation (2026-12-11)

- **A1–A3 + B1 (focus): DONE / PASS** — see `R03_1_UX_RECOVERY_REPORT.md`.
- **Signal Field (B2/B3 visual+search): DONE locally** — see `R03_2_SIGNAL_FIELD_REPORT.md`.
- Remaining P1: B2 metric meta chips, B3 nav density (partially via sidebar), B4 graph tooltips, B5 empty-DB onboarding.
- P2 deferred as planned.

## Workstream A — P0 (release blockers)

### A1. Detail layout overflow at 320 px
- **Problem:** document width 360 on repository & developer detail (`index.json`).
- **Files:** `web/src/styles.css`, `web/src/pages/RepositoryDetailPage.tsx`, `DevelopersPage.tsx` / detail components.
- **Acceptance:** at 320/390/768/1440 `scrollWidth <= viewport`; evidence tables scroll internally or stack; screenshot re-capture in `R03_VISUAL_REVIEW`.
- **Test:** Vitest layout or Playwright assertion on `documentElement.scrollWidth`.

### A2. Filters overflow at 320 px
- **Problem:** 2 px overflow + Min/Max stars label wrap (`mobile-320__repositories.png`).
- **Files:** Repositories filter markup + `styles.css` grid tracks.
- **Acceptance:** controls in one column on narrow; labels not orphaned; no horizontal scroll.

### A3. EcoGraph accessibility
- **Problem:** transfer PR #6 `role="img"` → `role="group"` + stable accessible name.
- **Files:** `web/src/components/EcoGraph.tsx`.
- **Acceptance:** existing graph a11y unit tests (from PR #6 patterns) pass; keyboard focus retained.

---

## Workstream B — P1 (usability)

| ID | Task | Acceptance |
| --- | --- | --- |
| B1 | Stable filter input focus (no remount) | typing preserves focus; regression test |
| B2 | Metric meta chips on mobile | 320/390 readable without 5-line clumps |
| B3 | Nav overflow/menu <768 | one primary nav row or ARIA menu |
| B4 | Graph label tooltip/full name | focus/hover shows full `owner/name` |
| B5 | Empty-DB / empty-list onboarding | actionable copy without inventing metrics |

---

## Workstream C — P2 (defer unless time)

- C1 comparison views · C2 search UI · C3 privacy badges · C4 theme polish

---

## PR #6 transfer checklist (explicit)

| Transfer | Target |
| --- | --- |
| ✅ PRE-BETA-UX-001 grid | `styles.css` |
| ✅ Filter overflow | Repositories filters |
| ✅ Filter focus remount | filter inputs |
| ✅ EcoGraph role/name | `EcoGraph.tsx` |
| ❌ Demo data / `web/src/preview/**` | do not merge |
| ❌ Pages workflows | do not merge |
| ❌ Expired security exceptions | do not merge |

---

## Suggested sequence (implementation stage)

1. A1 + A2 together (shared grid CSS).  
2. A3 + B1 (graph + filters).  
3. B2–B5.  
4. Re-run visual capture (same viewports) and attach diffs to R03 acceptance.  
5. Frontend lint/typecheck/tests/build + npm audits remain 0.

---

## Out of scope (later train)

R04 Docker/runtime · R05 real data · R06–R07 launch. **Public Beta remains NO-GO** until those stages exit clean.
