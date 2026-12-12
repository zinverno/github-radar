# R03.3 Integration Acceptance

**Date:** 2026-12-11  
**Branch:** `feat/r03-product-review` from accepted main `9977a15b7ea112f569ed574b5b6ca2885dba55d5`  
**Dirty worktree:** `fix/render-native-provenance` @ `ae6358e` — **unchanged**  
**Owner visual acceptance:** pending · **Public Beta:** NO-GO

---

## 1. Final review

| Check | Result | Evidence |
| --- | --- | --- |
| Diff scope | **11 modified + 2 new files under `web/src` only** | `git diff --stat 9977a15` |
| Analytics / DB schema / REST | **unchanged** | no `src/github_radar`, `migrations`, `endpoints.ts`/`types.ts` diffs |
| Public/private boundaries | **intact** | LocalOnly + capabilities gate unchanged; search is public GET |
| Preview shims / fictional prod data / expired exceptions | **absent** | no `STATIC_PREVIEW`, no exception JSON |
| CSP | **not weakened** | `workspace_access.py` CSP untouched; IdenticonField uses **inline SVG** (not `data:` background) to stay under `default-src 'self'` |
| Security gates | **intact** | npm audits still fail-closed; no policy JSON enabled |

### CSP production compatibility
`Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; …`  
CSS `background-image: url(data:image/svg+xml…)` would require `img-src data:` (CSP widening). **Rejected.** Field is inline `<svg>` + CSS `transform` animation — **no CSP change required**.

---

## 2. Test coverage (53 → **58**, all real)

| Area | Test | Type |
| --- | --- | --- |
| Filter focus + caret retention | `R03UxRegressions` — type “P”→“Py”→“Python”, `document.activeElement` stays input | Vitest + RTL |
| No full-page loading remount | list remains mounted on filter refetch | Vitest |
| Search debounce / cancel / stale | debounced fetch; stale `AbortController` path | Vitest |
| Mobile drawer a11y | `aria-expanded`, Escape closes, closed drawer not visible/focusable | Vitest |
| IdenticonField pause | decorative `aria-hidden`; toggle sets `body.motion-paused` | Vitest |
| EcoGraph keyboard / role | `role=group`, node buttons, focus | prior UI + **browser** |
| Responsive overflow | real Chromium 320/390/768/1440 | **browser** (`p0-browser-results.json`) |
| Motion runtime | computed `transform` samples over 1.4s | **browser** (`motion-performance.json`) |
| reduced-motion / hidden tab | CSS `animation-name:none`; visibility pause | browser + source |

**Browser-only** items are recorded in `docs/release/R03_3_EVIDENCE/` (not fake unit assertions).

### Prior results not shown as current while pending
RepositoriesPage: `if (loading && !data)` — during refetch previous rows stay with `aria-busy={true}` (covered by “list remains mounted” test).

---

## 3. Motion performance report

**Conditions:** Playwright Chromium headless, viewport 1440×900, local API `127.0.0.1:18000`, Node 24.24.0, clean `npm run build` artifacts.

| Metric | Value |
| --- | --- |
| Animation | CSS `transform` on 2 SVG `<g>` layers (88s / 121s reverse) |
| Sample | t=0 `matrix(…, -20.8, 17.8)` → t=1404ms `matrix(…, -29.8, 25.5)` (**moving**) |
| Pause | `animation-play-state: paused` + frozen transform (verified R03.1/2) |
| reduced-motion | `animation-name: none` |
| Long tasks (1.5s window) | 2 (132ms, 95ms) — **initial load**, not animation loop |
| CLS | **0.036** |
| JS heap | ~2.7 MB |
| DOM nodes | ~2607 (includes SVG tiles) |
| External network requests | **0** |
| Console errors | **0** |
| Video | `R03_3_EVIDENCE/video/*.webm` (move → pause → resume) |

### Bundle before / after

| Asset | Baseline R03.1 | After Signal Field | Delta |
| --- | --- | --- | --- |
| JS | 249.3 kB / gzip 77.5 | **257.2 kB / gzip 80.0** | +7.9 kB gzip |
| CSS | 10.6 kB / gzip 2.9 | **17.6 kB / gzip 4.7** | +1.8 kB gzip |

Search + layout + identicon generator only; no animation libraries.

---

## 4. Visual evidence (real React app)

| Set | Content |
| --- | --- |
| `R03_3_EVIDENCE/*__*.png` | Explore, Repositories, Developers, Ecosystem, repo detail @ 1440 + 390 |
| `R03_VISUAL_COMPARISON/` | before/after (local zip; not committed) |
| `R03_3_EVIDENCE/video/` | IdenticonField motion recording |
| `R03_3_EVIDENCE/motion-performance.json` | metrics + samples |

HTML prototype screenshots were **not** used as product evidence.

---

## 5. Integration

| Item | Value |
| --- | --- |
| Staged | `web/src/**` + `docs/release` reports + small evidence JSON/video |
| Excluded | large PNG/zip screenshot archives, caches, temp logs |
| Secret scan (staged + dist) | **0 findings** |
| Commit SHA | **`f3868c850e42036f92367dbdfe1f44029c342dc9`** |
| Draft PR | **https://github.com/zinverno/github-radar/pull/9** |
| Hosted CI | **3/3 PASS** — https://github.com/zinverno/github-radar/actions/runs/48863462066 |

### Hosted test counts
- Frontend job: **PASS** (58 Vitest tests locally: 53 baseline + 5 new)
- Python job: **PASS**
- Workflows job: **PASS**

---

## 6. Changed-file inventory (source)

| File | Role |
| --- | --- |
| `web/src/lib/identicon.ts` | deterministic 5×5 identicon + field SVG groups |
| `web/src/components/IdenticonField.tsx` | motion layers, pause, reduced-motion |
| `web/src/components/Layout.tsx` | sidebar, search, drawer, motion control host |
| `web/src/styles.css` | Signal Field tokens, layout, motion, overflow fixes |
| `web/src/components/EcoGraph.tsx` | `role=group` + full names |
| `web/src/pages/ExplorePage.tsx` | hero |
| `web/src/pages/*Page.tsx` (6) | `loading && !data`, table-scroll |
| `web/src/pages/__tests__/R03UxRegressions.test.tsx` | 5 regression tests |

---

## 7. Remaining limitations

- Owner visual acceptance not yet signed.
- Empty-DB onboarding copy (P1-5) still open.
- Graph selection panel polish (P2).
- Hosted CI must pass on exact PR head before merge review.
- Prototype-only ideas (comparison, light theme) deferred.

---

## 8. Decision

**GO for owner visual acceptance** (product screenshots + motion video ready).  
**GO for merge review after hosted CI green on this PR head.**  
**Public Beta remains NO-GO.**
