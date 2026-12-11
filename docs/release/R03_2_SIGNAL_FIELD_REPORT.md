# R03.2 Signal Field — Report

**Date:** 2026-12-11  
**Design pack:** `github-radar-signal-field.zip` (`DESIGN_SPEC.md`, `index.html` prototype — **reference only**, not production)  
**Applied to:** real React SPA in `feat/r03-product-review` (API + types remain source of truth)

---

## 1. Visual system / layout (B1)

| Item | Implementation | Status |
| --- | --- | --- |
| Tokens | `--bg/rail/panel/line/fg/muted/signal/warn/blue`, radii, mono, sidebar 218px in `styles.css` | **DONE** |
| Graphite + restrained lime | applied; borders thin; no card-grid explosion | **DONE** |
| Desktop sidebar | `Layout.tsx` — Discover / Analyze / Local only groups | **DONE** |
| Compact topbar + breadcrumb + search | `site-topbar`, `SearchBox` (existing `/api/v1/search` contract) | **DONE** |
| Mobile drawer | `<900px`, `aria-expanded`, Escape, focus return to toggle, overlay, closed not focusable (`hidden`) | **DONE** |
| Local-only visibility | AI/Workspace only when `capabilities.mode === "local"` | **DONE** (existing gate) |
| Explore hero | “Find the signal. Before the hype.” + 2 CTAs + freshness tag | **DONE** |
| Hero compact | min-height 220px; lists visible without marketing wall | **DONE** |
| Tabular numbers | `.num`, `.kpi-value` `tabular-nums` | **DONE** |
| Null vs 0 / scoring / schema / REST | unchanged | **PRESERVED** |

## 2. IdenticonField (B2) — signature motion

| Requirement | Implementation | Evidence |
| --- | --- | --- |
| 5×5 symmetric own seeds | `web/src/lib/identicon.ts` (FNV hash + LCG; 15 mirrored cells) | source |
| Muted pastels on dark tiles | `COLORS` + ambient tile fills | source |
| 560×480 tile, 88s / 121s reverse | `fieldTileUrl(1|2)` + CSS `identicon-drift` | source |
| Hero strong / shell subtle | `--hero` vs `--ambient` opacity/mask | screenshots |
| Pause/resume control | `.motion-toggle` (outside `aria-hidden`) | motion test |
| prefers-reduced-motion | `animationName: none` | REDUCED check |
| Pause when tab hidden | `visibilitychange` → `body.motion-paused` | source + motion test |
| Decorative | `aria-hidden`, `pointer-events:none` on field | source |
| No CLS / no per-frame DOM | CSS `background-position` only; SVG data URI built once (`useMemo`) | source |
| No CDN / fonts / HTTP | data URI local only | **0 external requests** |
| CSP/allowlist | data-URI SVG; no new remote origins | secret-scan + request log |

**Motion test:** background-position changes over 600ms; after pause `animation-play-state: paused` and position **frozen**; reduced-motion `animation-name: none`; **0** external requests; **0** console errors.

**Note:** not a static image — verified animated CSS background with measured position deltas.

## 3. Search & data (B3)

- Uses existing `GET /api/v1/search?q=&limit=` (`repositories` array).
- Debounce 250ms, `AbortController` cancel, clear button, no-result / error notes, Enter → first hit, Escape clears.
- Does **not** replace Repositories filters/sort/trend/language/stars/archived/forks/pagination/URL state.
- Local identicon fallback generator present (`localAvatarDataUri`) — **not** used as fake GitHub avatars in this pass; no new external avatar requests.
- Metric meta / empty copy still evidence-based; public empty state does not leak CLI credentials.

## 4. Dependency / asset inventory

| Asset | Change |
| --- | --- |
| npm deps | **unchanged** (audit 0/0) |
| New source | `lib/identicon.ts`, `components/IdenticonField.tsx`, `Layout.tsx` rewrite, `styles.css` Signal Field block, Explore hero |
| External assets | **none** (inline SVG data URIs) |
| Prototype hash-router / demo dataset | **not imported** |

## 5. State & accessibility matrix (sample)

| State | Heading / behavior | 320 | 1440 |
| --- | --- | --- | --- |
| Populated Explore | Find the signal… | ok | ok |
| Repositories | Repositories | ok | ok |
| Repo / developer detail | entity names | ok | ok |
| Missing repo/topic/dev | Something went wrong | ok | ok |
| Invalid URL | Page not found | ok | ok |
| Workspace / AI local | gated pages | ok | ok |
| Keyboard | skip link, graph focus, drawer Escape | verified in P0 + motion | |

## 6. Performance notes

- Field layers: 2 CSS background layers, SVG tile generated once per mount (`useMemo`).
- No `setInterval` / RAF loop.
- Bundle: JS ~257 kB gzip ~80 kB (vs 249 kB before hero/search) — +8 kB gzip acceptable for search+identicon.

## 7. Constraints & remaining blockers

| Constraint | Status |
| --- | --- |
| No VPS/deploy/merge/push | **respected** |
| No live collection / paid AI | **respected** |
| No PR #6/#7 merge | **respected** |
| Dirty `ae6358e` preserved | **verified** |
| Scoring/schema/REST unchanged | **verified** |
| Comparison / new analytics / light theme | **deferred** (as planned) |

**Remaining:** hosted CI after review; R04+ deploy; empty-DB onboarding polish (P1-5); graph selection panel polish.

---

## 8. Decision

**GO for integration review (R03.1 + R03.2 local).**  
**Public Beta remains NO-GO.**
