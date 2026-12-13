import { Link, useParams, useSearchParams } from "react-router-dom";
import { EmptyState, ErrorState, Loading } from "../components/basic";
import { ConfidenceBar, TrendBadge } from "../components/confidence";
import { LevelTag, Property } from "../components/misc";
import { Identicon } from "../components/Identicon";
import { Pager } from "../components/Pager";
import { pageOffset, sharedLink, mapLink } from "../lib/catalog";
import { topicDetail } from "../lib/endpoints";
import { pct, plain, score } from "../lib/format";
import { observationWindowLabel } from "../lib/trends";
import { useAsync } from "../lib/useAsync";

export function TopicDetailPage() {
  const { name = "" } = useParams();
  const [params, setParams] = useSearchParams();
  const { data, loading, error, reload } = useAsync(["topic", name], () =>
    topicDetail(name, "7d"),
  );

  if (loading) return <Loading label="Loading topic…" />;
  if (error) return <ErrorState error={error} onRetry={reload} />;
  if (!data) return <EmptyState>No data.</EmptyState>;

  const aggregate = data.aggregate;
  const shared = params.get("shared");
  const rows = shared ? data.repositories.filter(row => row.topics?.includes(shared)) : data.repositories;
  const partial = data.repositories.length < data.repository_count;
  const related = data.graph?.related_topics ?? [];
  const noSharedDevelopers = related.every(row => row.shared_developer_count === 0);
  const offset = pageOffset(params.get("offset"));
  const limit = 10;
  return (
    <div>
      <header className="page-head">
        <div className="identity">
          <Identicon kind="TOPIC" id={data.name} size={52} />
          <div>
            <h1>{data.name}{shared && <> × {shared}</>}</h1>
            <p>{plain(data.repository_count)} projects tagged {data.name}{shared && ` · ${rows.length} also tagged ${shared} in the loaded set`}.</p>
          </div>
        </div>
        {data.id != null && <Link className="button primary" to={mapLink("TOPIC", data.id)}>Focus on map →</Link>}
      </header>
      {shared ? <div className="notice">Shared tags describe project metadata. They do not prove collaboration.{" "}
        <Link to={`/topics/${encodeURIComponent(name)}`}>All {data.name} projects →</Link></div> : <>
        <div className="grid topic-summary">
          <div className="card card-body">
            <h2>Topic coverage</h2>
            <p><strong>{plain(data.repository_count)}</strong> tracked projects · <strong>{plain(data.graph?.centrality?.degree)}</strong> connected topics</p>
            {aggregate && <small>Confidence in this aggregate · <LevelTag level={aggregate.confidence.level} /> {score(aggregate.confidence.score)}</small>}
          </div>
          <div className="card card-body">
            <h2>Historical coverage</h2>
            <p>{aggregate?.share_with_momentum != null &&
              <><strong>{Math.round(aggregate.share_with_momentum * 100)}%</strong> with Momentum · </>}
              {aggregate?.avg_momentum != null
                ? `Mean momentum ${score(aggregate.avg_momentum)}` : "Momentum unavailable"}</p>
            <small>Open a project to check its actual observation window.</small>
          </div>
        </div>
        {related.length > 0 && <section>
          <h2>Related topics</h2>
          {noSharedDevelopers &&
            <p className="muted">No shared developers observed across these intersections.</p>}
          <ul className="card plain-list related-topics">
            {related.map(row => <li className="related-row" key={row.topic}>
              <Identicon kind="TOPIC" id={row.topic} size={36} />
              <div><Link className="full-name" to={`/topics/${encodeURIComponent(row.topic)}`}>{row.topic}</Link>
                <small><strong>{plain(row.shared_repository_count)} shared projects</strong>
                  {!noSharedDevelopers && ` · ${plain(row.shared_developer_count)} shared developers`}
                  {" · "}{row.confidence.level.toLowerCase()} confidence</small>
              </div>
              {row.shared_repository_count > 0 && <Link className="button" to={sharedLink(data.name, row.topic)}>See shared →</Link>}
            </li>)}
          </ul>
        </section>}
      </>}
      <header className="section-title"><h2>{shared ? "Shared projects" : "Projects in this topic"}</h2>
        <span className="muted">{rows.slice(offset, offset + limit).length} of {rows.length} {partial ? "loaded matches" : "projects"}</span>
      </header>
      {partial && <p className="notice">Preview of the first {data.repositories.length} of {data.repository_count} projects. Shared results cover only these rows. Open the map for all direct neighbors.</p>}
      <section className="card">
        <ul className="plain-list">
          {rows.slice(offset, offset + limit).map(row => (
            <li className="related-row" key={row.full_name}>
              <Identicon kind="REPOSITORY" id={row.id ?? row.full_name} size={36} />
              <div>
                <Link to={`/repositories/${row.full_name}`} className="full-name">{row.full_name}</Link>
                <small>★ {plain(row.stars)} stars at last observation</small>
                {row.trend?.window && <div className="repo-meta">
                  <TrendBadge {...row.trend} />{row.stars_growth_pct != null && pct(row.stars_growth_pct / 100)}
                  {observationWindowLabel(row.trend.window, row.trend.window_days)}
                  {row.momentum && ` · Momentum ${score(row.momentum.score)}`}
                  <ConfidenceBar value={row.confidence.score} level={row.confidence.level} />
                </div>}
              </div>
              {row.id != null && <Link className="button" aria-label={`View ${row.full_name} on map`} to={mapLink("REPOSITORY", row.id)}>Map</Link>}
            </li>
          ))}
        </ul>
        {rows.length <= offset && <EmptyState>No projects on this page.</EmptyState>}
        <Pager offset={offset} total={rows.length} limit={limit} onPage={n => {
          const next = new URLSearchParams(params);
          if (n) next.set("offset", String(n)); else next.delete("offset");
          setParams(next);
        }} />
      </section>
      {data.graph && (
        <details className="card">
          <summary className="card-header">Graph footprint · {data.name}</summary>
          <div className="card-body">
            <Property label="Repositories">{plain(data.graph.reach.repositories)}</Property>
            <Property label="Connected topics">{plain(data.graph.centrality?.degree)}</Property>
            <Property label="Contributing developers">{plain(data.graph.reach.contributing_developers)}</Property>
            <Property label="Owning developers">{plain(data.graph.reach.owning_developers)}</Property>
            <Property label="Associated developers">{plain(data.graph.reach.associated_developers)}</Property>
          </div>
        </details>
      )}
    </div>
  );
}
