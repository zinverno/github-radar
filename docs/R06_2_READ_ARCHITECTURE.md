# R06.2 ADR — Reuse public reads within one PostgreSQL snapshot

Decision for the single-worker image. Baseline `4b60ef98406336fcd2374456baba7ba623cd530a`
is the merge of PR #18. No schema, collector, scoring or deployment change is required.

## Why these paths

With 1,000 one-observation synthetic repositories the second Explore read still
loaded 10,112 ORM instances. Of 1,684 ms end to end, catalog loading took 761 ms,
the ecosystem report 386 ms and FastAPI response serialization 0.11 ms.
The next 100-node page took 1,202 ms, including another full graph and centrality
pass. At 500 repositories even one browser missed the 20 s graph deadline in
all three runs. At 5,000 the Web cgroup killed Explore while selecting the
topic intersection. Keeping every candidate's overlap sets alive was unnecessary.

| Alternative | Decision and reason |
| --- | --- |
| Bounded versioned in-process reuse | Use the existing exact Python builders. A single worker serves many identical read snapshots between manual writes. |
| Materialized PostgreSQL projections | Defer. They would need a versioned refresh, publication transaction, storage, permissions and parity tests. Reconsider for frequent invalidation, multiple replicas or costly cold starts. |
| Bounded graph reads | Combine exact pages with reuse. Smaller SQL subsets alone cannot supply global degree, components or bridge evidence. Incremental viewport loading would require separate global facts and an explicit partial-view contract. Revisit when transfer or rendering dominates. |

## Read contract

* Only the public PostgreSQL dependency attaches this cache. Each request opens
  a read-only REPEATABLE READ transaction, then hashes the postmaster start
  time and `pg_current_snapshot()` in that transaction. The token describes
  visibility on one dedicated primary. A timestamp maximum alone misses edits,
  link removals and same-instant enrichment. No response is served on failure
  to obtain a snapshot. A committed change is visible to the next new snapshot.
  Unrelated transactions can evict useful entries. Restart the worker when
  switching database targets or restoring a database.
* One generation per app. Drop entries on revision mismatch. Coalesce fills by
  fixed projection name and validated 1/7/30-day window where applicable. A
  request finishing against an older snapshot cannot populate the new one.
  Custom report limits, filters, offsets and search terms never create keys.
  Failed fills release the lock. Empty observation history bypasses retention.
* Cache only read-only derived values. ORM rows live in the request session.
  Score inputs, ranking, evidence sets and sort order are unchanged. Compute
  wall-clock freshness and request-specific selections per response. No HTTP
  cache, authorization result or private workspace state is shared.
* At most 16 keys and 128 MiB of estimated retained Python objects. Count shared
  objects once per entry, conservatively charging shared data again across entries.
  Bypass storage on overflow. The estimate excludes allocator overhead, temporary
  builders, in-flight readers and response buffers. The Web cgroup remains the
  hard 512 MiB boundary. A large catalog can lose cache benefits.
* Explore selects the minimum qualifying pair in the existing total order,
  retaining only the current winner. Full relationship reports keep their
  original contract. Graph pages reuse nodes, scores and edges. Only node and
  edge page limits increase to 1,000. The client fetches the complete projection
  and checks revision, total and page sizes. Missing, mixed or oversized results
  show an error with retry. The display safety limit is 100,000 rows per kind.
  At most 54 nodes are drawn. Full edge totals remain visible.
* Ten contexts used up to 30 sockets. Uvicorn counts idle connections and
  rejects at the threshold. Use 32 in the image. Keep two read slots and
  two DB connections. A cache trial with a 3 s admission deadline still lost
  8/10 cold Explore loads before SQL. Allow 8 s to wait for a slot, separately
  from the unchanged 3 s pool checkout and 5 s statement deadlines. Requests
  already running CPU work can outlive these deadlines.

## Validation and limits

Same local image dependencies, 1 CPU / 512 MiB Web and 1.5 CPUs / 1 GiB
PostgreSQL 16. Ten independent Chromium contexts simultaneously opened Explore,
Ecosystem or a 5/3/2 mix with Topics. Each scenario used one fresh-worker wave
and two warm waves. Direct Explore used one cold and five warm bursts of ten
complete responses. No retries. Fixture has 8,112 topics, 13,000 links, no
contributors and one snapshot per repository. Percentiles use nearest rank.

| Gate | Baseline | Candidate |
| --- | ---: | ---: |
| Warm Explore successes | 18/50 | 50/50 |
| Warm Explore p95 among successes | 5,516 ms | 199 ms |
| Cold + warm browser loads with all responses successful | 4/90 | 90/90 |
| Next 100-node page, isolated sample | 1,202 ms | 33.87 ms |
| 5,000-repository cold Explore probe | OOM kill | 15.07 s, 248 MiB peak |

The candidate passed the 1,000-repository workload. One deliberate 40-socket
overload returned 503, then readiness and Explore succeeded on the same worker.
The graph still transfers about 1.9 MiB per load. Cold ten-browser graph p95
was 10.34 s, warm 12.46 s. These include client contention on the test host.
Warm mixed Explore p95 was 75 ms inside ASGI and 1,069 ms from the browser
driver's request event to the response event. The API gate measures complete
HTTP responses in the separate ten-client bursts. It does not bound browser time.

A 64 MiB trial passed at 1,000 but could not retain both graph projections at
5,000. Three single-browser loads missed the deadline. The 128 MiB budget
covers the measured 102.5 MiB of retained graph, Explore and Topics entries
at 5,000. All three single-browser loads then completed with 65,000 links.
A separate baseline with only the streamed intersection also survived cold
Explore at 5,000. The graph probe gives no ten-user guarantee at this size.

Revalidate on deeper history, dense contributor data, concurrent writes and
representative clients before expanding the supported envelope. No public SLA
or production capacity follows from this synthetic result.
