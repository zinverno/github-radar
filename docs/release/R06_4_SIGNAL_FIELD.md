# R06.4 · Signal Field v2

The existing React application keeps its route paths and read-only API. This change
covers catalog navigation, presentation of stored evidence and graph interaction.
The release boundary still requires operator approval.

## Where each view gets its evidence

| View | Existing source | Interaction and limits |
| --- | --- | --- |
| Discover | `/explore`, `/topics` | Open the hub, inspect shared tags or trace a push to a project. With no measured Momentum, the six-topic preview reads the globally coverage-ordered list. Otherwise it preserves the API's total Momentum order. |
| Projects | `/repositories` | 25 at a time, regular or compact. Seven server sorts and catalog filters. Star bounds use `min_stars` and `max_stars` on the wire. The text filter searches the current page. Global search is always available. |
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

The supplied five-by-five section masks have fixed meanings. Entity tiles use
local, type-specific seeds. The logo has 25 stationary cells and one 3.3-second
scan, link and signal sequence. The hero field is decorative and finite.
Reduced motion keeps the final mark. The toggle also controls the field.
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
- Repeat the frozen product oracle and the bounded cold/warm browser and API
  matrix on an offline catalog and an independent synthetic dataset. Retain
  errors and request counts. The operator keeps real screenshots and workload
  traces outside Git.
