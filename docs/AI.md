# AI synthesis layer (Phase 5)

The private `ai` command group explains repository, topic, developer, ecosystem
and bridge observations. Analytics supplies all measurements and coverage
confidence. A model can still misquote a valid source or invent a cause.
Treat generated text as an interpretation that needs a factual check. Public
Web has no AI generation route and must receive no AI credentials.

1. **Deterministic, fingerprint-addressable evidence.** Each artifact's prompt
   is built from a canonical, allowlisted evidence bundle whose ids (`E1`,
   `E2`, ...) and sha256 *fingerprint* depend only on the underlying measured
   facts. Rebuilding the same evidence in any order produces the same ids and
   the same fingerprint.
2. **Cached, confidence-labelled results.** The synthesized artifact is keyed by
   (entity, artifact type, window, evidence fingerprint, prompt version, model)
   and replayed until the evidence actually changes. Its `confidence`
   (`LOW` / `MEDIUM` / `HIGH`) is derived from the same deterministic
   data-coverage confidence Phases 2–4 already compute — never from a model
   self-assessment.

## Data flow

```
snapshot history → analytics (Phases 2–4) → evidence builders (ai/evidence.py)
  → EvidenceBundle (stable E1.. ids + fingerprint)
  → render whole records and fingerprint the delivered subset
  → cache lookup (SqlArtifactStore, keyed by fingerprint+version+model)
       hit → replay artifact (no model call)
       miss → provider.generate_structured() with the shared attempt budget
       → validate schema (at most one repair) and check reference membership
       → persist AIArtifact + source evidence snapshot
```

`ai status` shows the configured provider, limits and the number of artifacts
currently cached per artifact type.

## The evidence allowlist

`ai/evidence.py` renders **only** explicit fields:

- *repository*: metadata, latest observed counters, window deltas, momentum,
  trend, confidence, topics, top contributors, snapshot history, plus (wrapped)
  README / latest releases / latest commits;
- *topic*: aggregate repository count, momentum, coverage confidence, the top
  contributing repositories;
- *developer*: login, display name, follower count, tracked-since, associated
  repositories, observed activity, ecosystem score, emerging classification,
  topic relevance, graph footprint — **never** e-mails, blogs, twitter handles,
  company, location or bio (contact/PII excluded by construction);
- *ecosystem*: graph scale, connectivity, hubs, top developer bridges;
- *bridge*: the bridge aggregate and per-bridge evidence between two topics.

The builder delimits repository descriptions, README text, releases and
commit messages as untrusted data and escapes nested delimiters. This reduces
ambiguity for a model. Instructions in those fields can still influence it.
Review outgoing content for secrets and personal information before any pilot.

The v2 renderer applies `AI_MAX_EVIDENCE_CHARS` to complete records, including
their headers and separators. It skips records that do not fit, keeps the
original IDs and refuses generation if no record fits. It derives the cache
fingerprint and persisted evidence JSON from those same records, including
observation times. Older prompt versions remain historical.

The service checks key-point references and inline `E<number>` references against
the delivered IDs before saving. An inline reference in a point must also
appear in that point's list. A reference failure stops generation without
another model call. Membership proves the cited record was available. It
cannot establish that the text follows from the record. Check quantities,
units, time coverage and causal interpretations separately.

Growth percentages arrive in percentage points. For example, 12 renders as
12.0%. Topic momentum with no coverage and average bridge score with no
developer bridges are unavailable. A missing history cannot support a
seven-day comparison.

## Caching and invalidation

Artifacts live in the `ai_artifacts` table (migration `0004`), unique on
`(entity_type, entity_key, artifact_type, window_days, source_fingerprint,
prompt_version, model)`.

- Re-running `ai repo acme/widget` with unchanged evidence is a **cache hit** —
  no model call, no spend.
- Changing a star count, a window, the prompt version or the model changes the
  key, so a stale-looking summary is never served as current.
- `--force` bypasses the lookup and re-synthesizes (replacing the artifact at
  the same key).
- A provider failure, validation failure or repair failure is **never**
  persisted; `--force` on a failed request leaves the previous artifact intact.
- Old artifacts are never deleted; `ai status` reports how many exist per type.

## Deterministic confidence

`ai/confidence.py` maps the deterministic coverage signals to the artifact's
`confidence`:

- repository → `repo_window_confidence` (snapshot count, span, base gap);
- topic → `TopicAggregate.confidence_level`;
- developer → strongest of the observed activity / emerging coverage levels;
- ecosystem → node-type presence (MEDIUM) escalated by the strongest bridge;
- bridge → strongest single bridge confidence (a lone well-evidenced bridge is
  never hidden behind thin ones).

## Provider behaviour

`ai/openai_compatible.py` talks to any OpenAI-compatible `chat/completions`
endpoint over httpx. The adapter handles errors as follows.

- **retry** — `429` with an acceptable `Retry-After` up to 120 seconds,
  `500`, `502`, `503`, `504` and transport failures have bounded retries.
- **fail fast** — `401` / `403` / `400` / `422` and other 4xx raise
  `AIProviderError` without retrying.
- **repair** — at most one repair request when the content is not valid
  JSON for the requested schema. A second failure raises
  `AIResponseValidationError` and nothing is persisted.
- **tokens** — each synthesis sums valid, nonnegative integer prompt and
  completion counts separately over all responses, including errors and
  malformed completions. A wholly unreported field stays null. A reported
  zero is preserved. If either count is missing for any attempt,
  `usage_complete` is false and the available numbers are subtotals.
  `http_attempts` and token fields describe the original generation even on
  a cache hit. The in-memory run ledger retains failed attempts as well.

## Bounded spend

`AI_MAX_REQUESTS_PER_RUN` limits physical model POST attempts per CLI run
or private API invocation. A shared `RunBudget` reserves one unit immediately
before each send, including retries, repair and retries during repair.
Each phase allows at most four transport attempts within the same overall
cap. A cache hit costs zero. Exhaustion raises `AIRequestLimitError`.
Separate commands or API invocations have separate allowances. A multi-case
pilot needs one shared ledger and an independent price limit. The limit
does not cover GitHub reads.

Textual evidence re-reads are also bounded: README ≤ 9000 chars
(1 h TTL cache), latest 5 releases ≤ 2000 chars each, latest 20 commits ≤ 400
chars each, with `github_evidence_requests` / `evidence_cache_hits` /
`evidence_cache_misses` counters.

## CLI reference

```
github-radar ai repo acme/widget [--window 7d] [--trend] [--force] [--json]
github-radar ai topic mcp [...]
github-radar ai developer alice [...]
github-radar ai ecosystem [...]
github-radar ai bridge mcp browser-agents [...]
github-radar ai status
```

`--json` prints the full `AIArtifact` (headline, summary, key points
with evidence ids, unknowns, confidence, tokens, source fingerprint) plus the
cache-hit flag — useful for piping into other tools. Human output prints
the same fields with each evidence preview trimmed to 600 characters.

## Configuration

| Variable | Purpose | Default |
| --- | --- | --- |
| `AI_API_KEY` | Bearer token for the chat endpoint (required for `ai *`) | — |
| `AI_BASE_URL` | chat endpoint base (`{base}/chat/completions`) | — |
| `AI_MODEL` | model id (also part of the cache key) | — |
| `AI_TIMEOUT_SECONDS` | per-request timeout | `60` |
| `AI_MAX_OUTPUT_TOKENS` | `max_tokens` in the request body | `2048` |
| `AI_TEMPERATURE` | sampling temperature | `0.2` |
| `AI_MAX_REQUESTS_PER_RUN` | HTTP attempt cap per run | `20` |
| `AI_MAX_EVIDENCE_CHARS` | cap on rendered evidence per prompt | `12000` |

Non-AI commands work without any `AI_*` configuration. `ai *` raise a clear
configuration error telling you which value to add to `.env`.

## Scope limits

- No agents, tool use, function calling, embeddings, vector store or retrieval;
- no scraping, outreach, notifications or schedulers. Optional repository
  text enrichment can make GitHub reads when configured.
- no model-derived metrics, rankings or scores — those stay deterministic,
  and the prompt explicitly forbids the model from producing them;
- no personal data: developer evidence excludes every contact/PII field.