import { useI18n } from "../lib/language";
import type { Message } from "../lib/messages";
import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { EmptyState, ErrorState, Loading } from "../components/basic";
import { ConfidenceBar, TrendBadge } from "../components/confidence";
import { Pager } from "../components/Pager";
import { StaleBadge } from "../components/StaleBadge";
import { listRepositories } from "../lib/endpoints";
import { Identicon } from "../components/Identicon";
import { ExternalLink, Tag } from "../components/misc";
import { mapLink } from "../lib/catalog";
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
const sortLabels: Record<RepoSort, [Message, Message]> = {
  last_seen: ["Last seen · newest", "Last seen · oldest"],
  name: ["Name · Z–A", "Name · A–Z"],
  stars: ["Stars · most", "Stars · fewest"],
  forks: ["Forks · most", "Forks · fewest"],
  momentum: ["Momentum · high", "Momentum · low"],
  stars_7d: ["Star change ↓", "Star change ↑"],
  trend: ["Trend ↓", "Trend ↑"],
};
const sorts = REPO_SORTS.flatMap(sort => (["desc", "asc"] as const).map((order, i) => ({
  sort, order, value: `${sort}:${order}`, label: sortLabels[sort][i]!,
})));

function Row({ row }: { row: RepositorySummary }) {
  const { t, ru, word, plain, pct, dateOnly, dateTime, observationWindowLabel } = useI18n();
  const [expanded, setExpanded] = useState(false);
  const extra = row.topics.length - 3;
  return (
    <li className="project-row">
      <Identicon kind="REPOSITORY" id={row.id ?? row.full_name} size={44} />
      <div className="repo-title">
        <Link to={`/repositories/${row.full_name}`} className="full-name">{row.full_name}</Link>
        {row.is_archived && <Tag>{t("Archived")}</Tag>}{row.is_fork && <Tag>{t("Fork")}</Tag>}
        {!!row.stale_days && <StaleBadge days={row.stale_days} />}
      </div>
      {row.description && <p className="project-description">{row.description}</p>}
      {row.topics.length > 0 && <div className="project-tags">
        {(expanded ? row.topics : row.topics.slice(0, 3)).map(t =>
          <Tag key={t} href={`/topics/${encodeURIComponent(t)}`}>{t}</Tag>)}
        {extra > 0 && <button type="button" aria-expanded={expanded}
          aria-label={expanded ? t("Show fewer topics") : ru ? `Ещё ${extra} ${word(extra, "topics")}` : `Show ${extra} more topics`}
          onClick={() => setExpanded(!expanded)}>{expanded ? t("Less") : `+${extra}`}</button>}
      </div>}
      {row.trend?.window && <div className="repo-meta">
        <TrendBadge {...row.trend} />
        {row.trend.growth_pct != null && pct(row.trend.growth_pct / 100)}
        <small>{observationWindowLabel(row.trend.window, row.trend.window_days)}</small>
        <ConfidenceBar value={row.confidence.score} level={row.confidence.level} />
      </div>}
      <div className="project-language">
        <span>{row.primary_language ?? t("Language unknown")}</span>
        <small title={`${t("Last seen")} ${dateTime(row.last_seen_at)}`}>
          {row.pushed_at ? `${ru ? "Изменения" : "Push"} · ${dateOnly(row.pushed_at)}` : `${t("Seen")} · ${dateOnly(row.last_seen_at)}`}
        </small>
      </div>
      <div className="numbers"><span>★ {plain(row.stars)}</span><small>{plain(row.forks)} {word(row.forks, "forks")}</small></div>
      <div className="row-actions">
        <Link aria-label={ru ? `Показать ${row.full_name} на карте` : `View ${row.full_name} on map`} to={mapLink("REPOSITORY", row.id)}>{t("Map")}</Link>
        <ExternalLink href={`https://github.com/${row.full_name}`} label={ru ? `Открыть ${row.full_name} на GitHub` : `Open ${row.full_name} on GitHub`}>GitHub</ExternalLink>
      </div>
    </li>
  );
}

export function RepositoriesPage() {
  const { t, ru, plain, trendDisplay } = useI18n();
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
  const filtered = filters.trend || filters.language || filters.minStars || filters.maxStars || filters.hideArchived || filters.hideForks;
  function patch(next: Partial<RepoFilters>, query = filter, dense = compact) {
    const params = repoFiltersToSearchParams({ ...filters, ...next });
    const replace = query !== filter || next.language != null || next.minStars != null || next.maxStars != null;
    if (query) params.set("filter", query);
    if (dense) params.set("view", "compact");
    if (searchParams.has("legacy")) params.set("legacy", "1");
    setSearchParams(params, { replace });
  }

  function reset() {
    const defaults = parseRepoFilters(new URLSearchParams());
    const params = repoFiltersToSearchParams({ ...defaults, sort: filters.sort, order: filters.order });
    if (compact) params.set("view", "compact");
    if (searchParams.has("legacy")) params.set("legacy", "1");
    setSearchParams(params);
  }

  if (loading && !data) return <Loading label={t("Loading repositories…")} />;
  if (error && !data) return <ErrorState error={error} onRetry={reload} />;
  if (!data) return <EmptyState>{t("No data yet.")}</EmptyState>;

  const items = data.items.filter(row => [row.full_name, row.description, ...row.topics]
    .some(field => field?.toLowerCase().includes(filter.trim().toLowerCase())));
  return (
    <div aria-busy={loading}>
      <header className="page-head catalog-head">
        <div>
          <h1>{t("Projects")}</h1>
          <p>{ru ? `Найдено проектов · ${plain(data.total)}` : `${plain(data.total)} matching projects`} · {filter ? `${items.length} ${t("of")} ${data.items.length} ${t("on this page")}` : t("Latest recorded counts")}</p>
        </div>
        <Link className="button" to="/topics">{t("Browse topics →")}</Link>
      </header>

      <form className="toolbar catalog-toolbar" onSubmit={(event) => event.preventDefault()}>
        <label>{t("Sort projects")}
          <select value={`${filters.sort}:${filters.order}`} onChange={event => {
            const option = sorts.find(item => item.value === event.target.value)!;
            patch({ sort: option.sort, order: option.order, offset: 0 });
          }}>
            {sorts.map(item => <option key={item.value} value={item.value}>{t(item.label)}</option>)}
          </select>
        </label>
        <label className="query">{t("Filter this page")}
          <input type="search" value={filter} placeholder={t("Name, description or tag…")} onChange={e => patch({}, e.target.value)} />
        </label>
        <button type="button" className="button compact-toggle" aria-pressed={compact} aria-label={t("Compact view")}
          onClick={() => patch({}, filter, !compact)}>{t("Compact")}</button>
        {(filtered || filter) && <button className="reset" type="button" onClick={reset}>{t("Reset filters")}</button>}
        <details className="more-filters">
          <summary>{t("Catalog filters")}
            {filtered ? t(" · Active") : ""}
          </summary>
          <div className="local-filters">
            <label>
              {t("Trend")}
              <select
                value={filters.trend}
                onChange={(event) => patch({ trend: event.target.value, offset: 0 })}
              >
                <option value="">{t("Any")}</option>
                {REPO_TRENDS.map((trend) => (
                  <option key={trend} value={trend}>
                    {trendDisplay(trend)}
                  </option>
                ))}
              </select>
            </label>
            <label>
              {t("Language")}
              <input
                type="search"
                value={filters.language}
                placeholder={t("e.g. Go")}
                onChange={(event) => patch({ language: event.target.value, offset: 0 })}
              />
            </label>
            <label>
              {t("Min stars")}
              <input
                type="number"
                min={0}
                value={filters.minStars}
                onChange={(event) => patch({ minStars: event.target.value, offset: 0 })}
              />
            </label>
            <label>
              {t("Max stars")}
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
              {t("Hide archived")}
            </label>
            <label>
              <input
                type="checkbox"
                checked={filters.hideForks}
                onChange={(event) => patch({ hideForks: event.target.checked, offset: 0 })}
              />
              {t("Hide forks")}
            </label>
          </div>
        </details>
      </form>

      {loading && <p role="status">{t("Updating results · Previous page remains visible.")}</p>}
      {error ? <ErrorState error={error} onRetry={reload} /> : <>
          {data.items.length > 0 && !data.items.some(row => row.trend?.window) &&
            <p className="muted history-note">{t("Growth unavailable. Each project needs two comparable observations.")}</p>}
          <section className={`card project-list${compact ? " compact" : ""}`}>
            {!items.length ? <EmptyState>{filter ? t("No matching projects on this page.") :
              t("No matching projects. Check your filters or return to the first page.")}</EmptyState> :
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
