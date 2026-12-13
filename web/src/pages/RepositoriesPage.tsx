import { Link, useSearchParams } from "react-router-dom";
import { EmptyState, ErrorState, Loading } from "../components/basic";
import { ConfidenceBar, TrendBadge } from "../components/confidence";
import { Pager } from "../components/Pager";
import { StaleBadge } from "../components/StaleBadge";
import { listRepositories } from "../lib/endpoints";
import { Identicon } from "../components/Identicon";
import { ExternalLink, Tag } from "../components/misc";
import { mapLink } from "../lib/catalog";
import { dateOnly, dateTime, pct, plain } from "../lib/format";
import { observationWindowLabel, trendDisplay } from "../lib/trends";
import {
  REPO_SORTS,
  REPO_TRENDS,
  parseRepoFilters,
  repoFiltersToSearchParams,
  type RepoFilters,
  type RepoSort,
} from "../lib/repoFilters";
import type { RepositorySummary } from "../lib/types";
import { useAsync } from "../lib/useAsync";

const LIMIT = 25;

function Row({ row }: { row: RepositorySummary }) {
  return (
    <li className="project-row">
      <Identicon seed={`REPOSITORY:${row.id ?? row.full_name}`} size={40} />
      <div>
        <div className="repo-title">
          <Link to={`/repositories/${row.full_name}`} className="full-name">{row.full_name}</Link>
          {row.is_archived && <Tag>Archived</Tag>}{row.is_fork && <Tag>Fork</Tag>}
          {!!row.stale_days && <StaleBadge days={row.stale_days} />}
        </div>
        {row.description && <p className="project-description">{row.description}</p>}
        <div className="repo-meta">
          {row.primary_language && <span>{row.primary_language}</span>}
          {row.topics.slice(0, 3).map(t => <Tag key={t} href={`/topics/${encodeURIComponent(t)}`}>{t}</Tag>)}
          <small title={`Last seen ${dateTime(row.last_seen_at)}`}>
            {row.pushed_at ? `Push · ${dateOnly(row.pushed_at)}` : `Seen · ${dateOnly(row.last_seen_at)}`}
          </small>
        </div>
        {row.trend?.window && <div className="repo-meta">
          <TrendBadge {...row.trend} />
          {row.trend.growth_pct != null && pct(row.trend.growth_pct / 100)}
          <small>{observationWindowLabel(row.trend.window, row.trend.window_days)}</small>
          <ConfidenceBar value={row.confidence.score} level={row.confidence.level} />
        </div>}
      </div>
      <div className="numbers"><span>★ {plain(row.stars)}</span><small>{plain(row.forks)} forks</small></div>
      <div className="row-actions">
        <Link className="button" aria-label={`View ${row.full_name} on map`} to={mapLink("REPOSITORY", row.id)}>Map</Link>
        <ExternalLink href={`https://github.com/${row.full_name}`} label={`Open ${row.full_name} on GitHub`}>GitHub</ExternalLink>
      </div>
    </li>
  );
}

export function RepositoriesPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const filters = parseRepoFilters(searchParams);

  const request = {
    limit: LIMIT,
    offset: filters.offset,
    sort: filters.sort,
    order: filters.order,
    language: filters.language || undefined,
    trend: filters.trend || undefined,
    minStars: filters.minStars ? Math.max(0, Math.floor(Number(filters.minStars)) || 0) : undefined,
    maxStars: filters.maxStars ? Math.max(0, Math.floor(Number(filters.maxStars)) || 0) : undefined,
    archived: filters.hideArchived ? false : undefined,
    fork: filters.hideForks ? false : undefined,
  };

  const { data, loading, error, reload } = useAsync(
    ["repositories", request],
    () => listRepositories(request),
  );

  const compact = searchParams.get("view") === "compact";
  const filter = searchParams.get("filter") ?? "";
  function patch(next: Partial<RepoFilters>, query = filter, dense = compact) {
    const params = repoFiltersToSearchParams({ ...filters, ...next });
    if (query) params.set("filter", query);
    if (dense) params.set("view", "compact");
    setSearchParams(params, { replace: query !== filter || next.language != null || next.minStars != null || next.maxStars != null });
  }

  if (loading && !data) return <Loading label="Loading repositories…" />;
  if (error && !data) return <ErrorState error={error} onRetry={reload} />;
  if (!data) return <EmptyState>No data yet.</EmptyState>;

  const items = data.items.filter(row => [row.full_name, row.description, ...row.topics]
    .some(field => field?.toLowerCase().includes(filter.trim().toLowerCase())));
  return (
    <div aria-busy={loading}>
      <header className="page-head">
        <div>
          <h1>Projects</h1>
          <p>{plain(data.total)} matching projects · Counts from the latest stored observations.</p>
        </div>
        <Link className="button" to="/topics">Browse topics →</Link>
      </header>

      <form className="toolbar" onSubmit={(event) => event.preventDefault()}>
        <label>
          Sort
          <select
            value={filters.sort}
            onChange={(event) => patch({ sort: event.target.value as RepoSort, offset: 0 })}
          >
            {REPO_SORTS.map((sort) => (
              <option key={sort} value={sort}>
                {sort.replace("_", " ")}
              </option>
            ))}
          </select>
        </label>
        <label>
          Direction
          <select
            value={filters.order}
            onChange={(event) =>
              patch({ order: event.target.value as "asc" | "desc", offset: 0 })
            }
          >
            <option value="desc">Descending</option>
            <option value="asc">Ascending</option>
          </select>
        </label>
        <label className="query">Filter this page
          <input type="search" value={filter} placeholder="Name, description or tag…" onChange={e => patch({}, e.target.value)} />
        </label>
        <button type="button" className="button" aria-pressed={compact} onClick={() => patch({}, filter, !compact)}>Compact view</button>
        <details className="more-filters">
          <summary>More filters
            {filters.trend || filters.language || filters.minStars || filters.maxStars || filters.hideArchived || filters.hideForks ? " · Active" : ""}
          </summary>
          <div className="local-filters">
            <label>
              Trend
              <select
                value={filters.trend}
                onChange={(event) => patch({ trend: event.target.value, offset: 0 })}
              >
                <option value="">Any</option>
                {REPO_TRENDS.map((trend) => (
                  <option key={trend} value={trend}>
                    {trendDisplay(trend)}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Language
              <input
                type="search"
                value={filters.language}
                placeholder="e.g. Go"
                onChange={(event) => patch({ language: event.target.value, offset: 0 })}
              />
            </label>
            <label>
              Min stars
              <input
                type="number"
                min={0}
                value={filters.minStars}
                onChange={(event) => patch({ minStars: event.target.value, offset: 0 })}
              />
            </label>
            <label>
              Max stars
              <input
                type="number"
                min={0}
                value={filters.maxStars}
                onChange={(event) => patch({ maxStars: event.target.value, offset: 0 })}
              />
            </label>
            <label>
              <input
                type="checkbox"
                checked={filters.hideArchived}
                onChange={(event) => patch({ hideArchived: event.target.checked, offset: 0 })}
              />
              Hide archived
            </label>
            <label>
              <input
                type="checkbox"
                checked={filters.hideForks}
                onChange={(event) => patch({ hideForks: event.target.checked, offset: 0 })}
              />
              Hide forks
            </label>
          </div>
        </details>
        {searchParams.size > 0 && <button className="button" type="button" onClick={() => setSearchParams({})}>Clear</button>}
      </form>

      {loading && <p role="status">Updating results · Previous page remains visible.</p>}
      {error ? <ErrorState error={error} onRetry={reload} /> : <>
          {data.items.length > 0 && !data.items.some(row => row.trend?.window) &&
            <p className="notice">Too little history on this page to measure change. Open a project to see its observations.</p>}
          <section className={`card project-list${compact ? " compact" : ""}`}>
            {!items.length ? <EmptyState>{filter ? "No matching projects on this page." :
              "No matching projects. Check your filters or return to the first page."}</EmptyState> :
              <ul className="plain-list">{items.map(row => <Row key={row.id} row={row} />)}</ul>}
            <div className="card-body">
              <Pager
                offset={data.offset}
                limit={data.limit}
                total={data.total}
                onPage={(offset) => patch({ offset })}
              />
            </div>
          </section>
      </>}
    </div>
  );
}
