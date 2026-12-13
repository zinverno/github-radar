# R06.4 · Signal Field v2

The existing React application keeps its route paths and read-only API. This change
covers catalog navigation, presentation of stored evidence and graph interaction.
The release boundary still requires operator approval.

## Where each view gets its evidence

| View | Existing source | Interaction and limits |
| --- | --- | --- |
| Discover | `/explore`, `/topics` | Open the hub, inspect shared tags or trace a push to a project. With no measured Momentum, the six-topic preview reads the globally coverage-ordered list. Otherwise it preserves the API's total Momentum order. |
| Projects | `/repositories` | 25 at a time, regular or compact. One selector sends the existing seven sort keys in either direction. Server filters include `min_stars` and `max_stars`. The text filter applies to the current page. Reset keeps sort and density. Regular rows show two description lines and three topics with a disclosure for the rest. The project detail keeps the full description. |
| Project | `/repositories/{owner/name}` | Latest stored counts, timestamps in UTC, tags, change, snapshot endpoints and graph relationships. Direct links to GitHub and to the typed map focus. `#observations` identifies the evidence section. |
| Topics | `/topics` | 40 per server page. Filter and alphabetical order apply to this page. The default order reflects catalog coverage. URL state retains the offset, order and filter. |
| Topic | `/topics/{name}?window=7d&repo_limit=100` | Show 10 projects per page from the returned members. `shared` checks actual tag membership. A topic beyond the endpoint limit gets an explicit preview warning. The map provides all direct neighbors. |
| Map | `/ecosystem`, `/ecosystem/nodes`, `/ecosystem/edges` | Focus on the report's leading topic, or the requested typed node. Select, inspect, refocus or open detail. Search the largest connected component on demand. |
| Developers and Bridges | `/developers`, developer details, `/bridges` and `/bridges/cross-topic` | Page through stored reports. Compare a submitted topic pair. When contributor evidence is absent the UI states the limitation and offers tag exploration. |
| Search | `/search` | Search tracked projects, topics and developers. Debounce 250 ms, cancel stale reads, up to eight matches per group. Use Ctrl/Cmd+K or the input, arrow keys, Enter and Escape. |

Navigation keeps the existing public capability checks for local-only routes.
No new generation endpoint, provider, client credential, data collection or ranking
parameter is involved. A missing comparison stays unavailable. A measured zero is
visible, percentage growth from zero is undefined, and partial windows carry
their measured duration. An aggregate confidence score and the share of projects
with Momentum answer different questions.

## Map contract

`focusType` and `focusId` together identify a node. `depth` accepts 1 or 2,
and `type` optionally filters destination nodes. Unknown selections get a
visible explanation. Every line joins the two endpoints of a returned edge.
Inspecting the source and target distinguishes ownership, contributions and tags.
Shared topics are an aggregate on the topic page. A co-occurrence degree can
differ from the count of direct project neighbors.

The shell reads capabilities first. The map then loads its report, the complete
node stream and the complete edge stream in order. Ten simultaneous cold tabs
can otherwise exhaust the accepted socket allowance during local font and icon
loads. Both streams use the same report revision, at most 1,000 rows per request
and 100,000 per stream. Changed revisions, missing pages, inconsistent totals
and unresolved endpoints lead to Retry.

Breadth-first traversal orders each distance by name and typed key. The initial
budget is 12 matches per requested hop. A second-hop match retains its actual
intermediate node even when filtering by type. The canvas stops at 54 nodes.
All edges between visible nodes are kept. Full names and all matches remain
available in pages of eight. Display counts distinguish matches, drawn nodes,
drawn edges and catalog totals.

Click, tap, Enter or Space selects. Focus here changes the URL. The previous
focus uses browser history. The canvas accepts drag, wheel, arrows, +/− and
0 or Home. Fit restores the viewport. Reset restores the default map.
On narrow displays use Show list for large touch targets and full names.

## Branding and review

The six five-by-five section masks keep their original meanings. Each active
pixel occupies one whole grid cell. Static masks combine horizontal runs in
one SVG path. The logo switches 25 stationary cells between Scan, Link and
Signal once in 3.3 seconds. Signal also supplies the favicon geometry.

The decorative hero repeats a 520 × 312 px SVG tile. CSS moves the strip
520 px to the left every 48 seconds, keeping each row at the same height.
The column opacity stays fixed so the field remains dim beside the text.
Every third identicon fades between two complete
masks on a shared grid, with staggered phases and a 24-second round trip.
The motion toggle and tab visibility pause both timelines in place. Reduced
motion shows the original static field and the final logo.

Entity tiles use eight local swatches. Projects use the stored repository ID.
Topics use the normalized tag and developers use the lowercased login, the
keys available across search, lists and graph labels. The graph still uses
typed numeric IDs for navigation. Project tiles have rounded corners, topics
are circular and developer tiles have nearly square corners. The full label
and type remain authoritative since small masks can collide.

The browser reads Geist variable Latin and Cyrillic locally from the
`@fontsource-variable/geist` 5.3.1 distribution under the
[OFL 1.1 license](../../web/src/brand/Geist-OFL.txt). Technical text uses
the system monospace stack. The isolated production build verifies exact
font and favicon bytes before copying them. The CSP stays unchanged.

## Regression checklist

- Run `npm ci`, `npm run lint`, `npm run typecheck`, `npm test` and
  `npm run build` in `web`. Run `python deploy/build_frontend.py` at the
  root with the usual isolated build environment.
- Check keyboard and touch navigation, direct entry, filtered pagination,
  browser Back and the snapshot anchor. Exercise grouped search with literal
  percent and underscore, empty results and a busy response.
- Validate one observation, partial and complete history, zero baseline,
  absent contributor evidence, empty data and graph revision mismatch.
- Check 1440, 1024, 768, 390 and 320 CSS pixels. Review motion preferences,
  visible focus, contrast and the list alternative.
- Watch Discover at 10, 30 and 60 seconds and across the 48-second seam.
  Pause and resume mid-transition. Switch tabs with and without a manual
  pause. With reduced motion the field should be static from first paint.
- Compare the masks at 16, 22, 32, 44 and 64 CSS pixels and fractional
  device scales. Check the shared edges and the empty cells. Verify the same
  project and topic in search, catalog, detail, the canvas and the inspector.
- Repeat the frozen product oracle and the bounded cold/warm browser and API
  matrix on an offline catalog and an independent synthetic dataset. Retain
  errors and request counts. The operator keeps real screenshots and workload
  traces outside Git.
