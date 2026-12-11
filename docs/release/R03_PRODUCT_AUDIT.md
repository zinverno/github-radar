# R03 Product Audit — GitHub Radar

**Date:** 2026-12-11  
**Code base:** `origin/main` `9977a15b7ea112f569ed574b5b6ca2885dba55d5` (post PR #8 merge)  
**Worktree:** `/home/zinvernix/projects/github-radar-r03` · branch `feat/r03-product-review`  
**Runtime:** isolated Ubuntu sandbox, PostgreSQL **16.16**, libpq **18.7** (native `VERIFIED`), local API on `:18000`  
**Dataset:** **R03-VISUAL-TEST** — synthetic, explicitly labeled, 8 repos / 5 developers / 5 topics with 8 snapshot dates. No live GitHub data.

**Visual evidence:** [`R03_VISUAL_REVIEW.zip`](R03_VISUAL_REVIEW.zip) · [`R03_VISUAL_REVIEW/`](R03_VISUAL_REVIEW/) (48 PNG + `index.json` + `NOTES.md`)

**Scope stop:** product audit + visual evidence only. UI implementation requires separate acceptance. Public Beta remains **NO-GO**.

---

## 1. Product inventory

| Surface | Public? | Implemented | Observed state (populated dataset) |
| --- | --- | --- | --- |
| Explore / Home | yes | KPI cards, highest momentum, top topics, emerging developers, ecosystem edges | Rich; footer notes measured evidence |
| Repositories | yes | Sort, direction, trend, language, min/max stars, hide archived/forks, pagination | Full list + filters |
| Repository details | yes | Summary KPIs, windows, confidence, topics, evidence links | Populated |
| Topics | yes | Topic aggregates | Populated |
| Topic details | yes | Members + aggregate | Populated |
| Developers | yes | List | Populated |
| Developer details | yes | Profile metrics + evidence | Populated |
| Ecosystem Graph | yes | Interactive graph (zoom/pan/reset), legend, components, centrality | Renders 18 nodes / 42 edges |
| Bridges | yes | Cross-topic bridge ranking | Populated |
| Private workspace | **private** | Session-gated watchlists/notes/status | Renders auth boundary (LocalOnly) |
| AI console | **private / unconfigured** | Gated generate/status | Shown as unconfigured without `AI_API_KEY` |

**Capability split:** public read model (GET allowlist) vs private workspace/AI (loopback + bearer). Footer and empty copy correctly disclaim “tracked dataset only”.

---

## 2. Visual review summary

| Viewport | Count | Overflow (automated) | Human notes |
| --- | --- | --- | --- |
| 1440×900 | 12 | none | Comfortable density; two-column Home; wide tables |
| 768 | 12 | none | Nav wraps to two rows; cards stack reasonably |
| 390 | 12 | none | Single column; filters stack |
| 320 | 12 | **3 screens** | Filter label/input cramped; detail tables clip (see P0/P1) |

Populated screens clearly show `R03-VISUAL-TEST` descriptions. Missing repository route captured as empty/error sample.

---

## 3. UX review

### 3.1 Navigation & information hierarchy
- Persistent top nav covers all surfaces; active state is visible.
- **Issue:** 8 items + brand wrap awkwardly on 320–390 (three rows). IA is flat; no grouping (Discover vs Analyze vs Private).
- **Issue:** Workspace/AI sit beside public nav without a visual privacy cue.

### 3.2 First-time user experience
- Home explains “Top signals…” but not *how* data gets in (collection/CLI) or that metrics need observation history.
- Stale badge (“Dataset last updated…”) is honest — good.
- **Gap:** no empty-state onboarding when DB is empty (we captured populated only).

### 3.3 Search, filters, discovery
- Repositories filters exist (sort/direction/trend/language/stars/toggles).
- **Issue (320 px):** “Min stars” / “Max stars” labels wrap into multi-line blocks; control pairing hard to scan (`mobile-320__repositories.png`).
- **Gap:** no free-text search on repositories/developers/topics in UI (API has search).

### 3.4 Analytical readability
- Momentum, growth %, observed days, coverage, confidence are co-located — good.
- **Issue:** dense meta lines (“★ 46 · growth +24.3% · momentum 3.50 · 9d observed…”) are hard to parse on small screens.
- Trend chips (`RISING`, `19 days stale`) help.

### 3.5 Comparison
- No side-by-side repo or developer comparison; only ranked lists and tables.
- **Gap:** cross-entity comparison is a product stretch (P2 unless required).

### 3.6 Graph interaction & accessibility
- Legend, counts, zoom/reset, keyboard hint (`press 0 to reset`) present.
- **Issue:** node labels truncate (`alice-testdev/s…`); topic nodes less readable.
- **Issue:** `EcoGraph` historically used `role="img"` (PR #6 fixes this to `role="group"` + naming) — still needed on product UI.
- Focus/keyboard path exists in preview work; verify transfer.

### 3.7 Mobile usability
- **320 px overflow:** `repo-detail` and `developer-detail` document width 360 vs 320 (**+40 px**) — likely wide evidence tables or sticky meta rows (`PRE-BETA-UX-001` class of bug).
- Repositories overflow **2 px** (grid min tracks).
- Pagination “1–8 of 8” + Previous/Next is usable.

### 3.8 Loading / empty / error consistency
- Missing repo captured; copy and layout need review against empty topic/developer cases (not all empty states shot in this pass).
- LocalOnly/AI unconfigured states are distinct — good.

---

## 4. PR #6 UX fixes to transfer (do **not** merge demo/Pages)

| PR #6 fix | Why transfer | Target files (product) |
| --- | --- | --- |
| **PRE-BETA-UX-001** shared grid min-width below 340 px | 320 px document overflow on detail screens | `web/src/styles.css` (grid/min-width) |
| Narrow **filter overflow** | Min/Max star rows cramped; 2 px overflow | filter layout in Repositories page / `styles.css` |
| Filter input **remount / focus loss** while typing | Productivity bug in filters | filter components (`web/src/pages/RepositoriesPage.tsx` or shared filter) |
| **EcoGraph a11y** `role="img"` → `role="group"` + names | Graph not announced as group; labels | `web/src/components/EcoGraph.tsx` |

**Do not port:** `web/src/preview/**` demo API, fictional dataset bundle, `static-preview*.yml` Pages workflows, expired security exception JSON.

---

## 5. Proposed improvements

### P0 — broken / release blocker

| ID | Proposal | Evidence | Files | Acceptance |
| --- | --- | --- | --- | --- |
| **P0-1** | Fix 320 px document overflow on repository & developer detail | `index.json`: `repo-detail` 360>320, `developer-detail` 360>320; `mobile-320__repo-detail.png` | `styles.css`, detail pages | `scrollWidth <= 320` at 320 px; no clipped evidence tables |
| **P0-2** | Fix 320 px filter grid overflow on Repositories | `repositories` 322>320; screenshot Min/Max stars wrap | `styles.css`, Repositories filters | `scrollWidth <= 320`; labels adjacent to controls |
| **P0-3** | Transfer EcoGraph accessible name/role fix | PR #6; product still needs it | `EcoGraph.tsx` | axe: no `img` role without name; group label stable |

### P1 — important usability

| ID | Proposal | Evidence | Files | Acceptance |
| --- | --- | --- | --- | --- |
| **P1-1** | Keep filter focus while typing (no remount) | PR #6 | filter inputs | typing does not drop focus; unit test |
| **P1-2** | Compact metric meta on small screens (wrap/chips) | `mobile-320__home.png` dense lines | list item components | readable at 320/390 |
| **P1-3** | Nav density / grouping or overflow menu below 768 | wrapped 3-row nav at 320/390 | `Layout.tsx` | single primary row or accessible menu |
| **P1-4** | Graph label ellipsis + tooltip/full name | ecosystem screenshot truncated labels | `EcoGraph.tsx` | full name on focus/hover |
| **P1-5** | Empty-state guidance for first-time / empty DB | no empty-DB screenshots; footer only | Home/Repositories empty | tells user how to collect/track |

### P2 — polish / optional

| ID | Proposal | Notes |
| --- | --- | --- |
| **P2-1** | Repo/developer comparison | product feature; defer |
| **P2-2** | Free-text search UI | API search exists |
| **P2-3** | Privacy badge on Workspace/AI nav | visual only |
| **P2-4** | Dark/light theme polish | out of audit scope |

---

## 6. Public vs private recap

- **Public:** Explore, Repositories, Repo detail, Topics, Topic detail, Developers, Developer detail, Ecosystem, Bridges, health/API.
- **Private:** Workspace (bearer + Host/Origin), AI console (unconfigured without key; admin boundary on loopback).
- **Not in scope this stage:** live collection, paid AI, public deploy.

---

## 7. R03 stop statement

Product inventory, visual evidence, and UX findings are complete. **No UI implementation performed.** Next stage requires explicit acceptance of `R03_UX_PLAN.md` priorities (start with P0-1..P0-3).
