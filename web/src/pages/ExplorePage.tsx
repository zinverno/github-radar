import { Link } from "react-router-dom";
import { Identicon } from "../components/Identicon";
import { FieldArt } from "../components/IdenticonField";
import { ExploreSignals } from "../components/IntelligenceCards";
import { ConfidenceBar, TrendBadge } from "../components/confidence";
import { EmptyState, ErrorState, Loading } from "../components/basic";
import { useAsync } from "../lib/useAsync";
import { explore, listTopics } from "../lib/endpoints";
import { compact, pct, score, plain } from "../lib/format";
import { observationWindowLabel } from "../lib/trends";
import type { ExploreBody, TopicRow } from "../lib/types";

const preview = 6;

function TopicList({ topics, total }: { topics: (TopicRow & { avg_momentum?: number | null })[]; total: number }) {
  return (
    <ul className="plain-list coverage-list">
      {topics.map(topic => (
        <li key={topic.name}>
          <Link to={`/topics/${encodeURIComponent(topic.name)}`}>
            <Identicon kind="TOPIC" id={topic.name} size={32} />
            <span>{topic.name}<span className="bar"><span style={{ width: `${100 * topic.repository_count / total}%` }} /></span></span>
            <small>{topic.avg_momentum != null &&
              `Mean ${score(topic.avg_momentum)} · `}{plain(topic.repository_count)} of {plain(total)}</small><span aria-hidden="true">›</span>
          </Link>
        </li>
      ))}
    </ul>
  );
}

function Coverage({ data }: { data: ExploreBody }) {
  // Explore supplies a momentum-ranked prefix. Only the topics endpoint orders the entire catalog by coverage.
  const { data: page, error, reload } = useAsync("coverage", () => listTopics(preview));
  if (error) return <ErrorState title="Could not load topic coverage" error={error} onRetry={reload} />;
  if (!page) return <Loading label="Loading topic coverage…" />;
  return <TopicList topics={page.items} total={data.tracked_repositories} />;
}

export function ExplorePage() {
  const { data, loading, error, reload } = useAsync("explore", () => explore("7d", 10));
  if (loading) return <Loading label="Loading catalog…" />;
  if (error) return <ErrorState error={error} onRetry={reload} />;
  if (!data) return <EmptyState>No data yet.</EmptyState>;

  const { developers, topics, edges } = data.ecosystem;
  const total = data.tracked_repositories;
  const hasMomentum = data.repositories_with_momentum > 0;
  return (
    <div className="discover-page">
      <section className="hero" aria-labelledby="hero-title">
        <FieldArt />
        <div className="hero-copy">
          <div className="eyebrow">Open source · Connected</div>
          <h1 id="hero-title">Find projects. Follow the connections.</h1>
          <p>Explore a tracked slice of GitHub. Start with a project or a technology and follow the evidence behind each link.</p>
          <div className="actions">
            <Link className="button primary" to="/repositories">Browse projects <span aria-hidden="true">→</span></Link>
            <Link className="button" to="/topics">Explore topics</Link>
            <Link className="button" to="/ecosystem">Open map</Link>
          </div>
        </div>
      </section>
      {data.freshness.stale_days != null && data.freshness.stale_days > 0 &&
        <p className="notice">Latest observation is {data.freshness.stale_days} days old. Counts may have changed.</p>}
      <ExploreSignals data={data} />
      <section>
        <div className="section-title"><h2>Start exploring</h2><small>{data.window_days}d window requested</small></div>
        <div className="grid">
          <section className="card">
            <header className="card-header">
              <h3>Topics by {hasMomentum ? "total momentum" : "project coverage"}</h3>
              <Link to="/topics">View all →</Link>
            </header>
            {!total || !data.topics.length ? <EmptyState>No topics observed yet.</EmptyState> :
              hasMomentum ? <TopicList topics={data.topics.slice(0, preview)} total={total} /> : <Coverage data={data} />}
          </section>
          <section className="card">
            <header className="card-header"><h3>Catalog coverage</h3><Link to="/ecosystem">View map →</Link></header>
            <div className="card-body">
              <div className="stats">
                <div><strong>{plain(total)}</strong>Projects</div>
                <div><strong>{plain(topics)}</strong>Topics</div>
                <div><strong>{plain(edges.tagged_with)}</strong>Tag links</div>
              </div>
              <div className="notice">
                <strong>{!total ? "No tracked repositories yet" : !hasMomentum ? "History is still building" : "Momentum coverage"}</strong>
                <p>{!total ? "No observations yet." : hasMomentum
                  ? `${plain(data.repositories_with_momentum)} of ${plain(total)} projects have a measured score.`
                  : `${plain(total)} tracked, but none have enough history for momentum. Growth needs at least two comparable snapshots.`}</p>
              </div>
              <p>{developers ? `${plain(developers)} observed developers · ${plain(edges.owns)} ownership links · ${plain(edges.contributes_to)} contribution links` :
                "Developer observations are not available in this sample."}</p>
              <Link to="/developers">Developer coverage →</Link>
            </div>
          </section>
        </div>
      </section>
      {hasMomentum && <section className="card">
        <header className="card-header"><h2>Highest momentum projects</h2><Link to="/repositories?sort=momentum">All projects →</Link></header>
        <ul className="plain-list card-body">
          {data.repositories.map(row => (
            <li className="repo-list-item" key={row.full_name}>
              <div className="repo-title">
                {row.id != null && <Identicon kind="REPOSITORY" id={row.id} />}
                <Link className="full-name" to={`/repositories/${row.full_name}`}>{row.full_name}</Link>
              </div>
              {row.trend && <TrendBadge {...row.trend} />}
              <div className="repo-meta">
                ★ {compact(row.stars)} · Momentum {score(row.score)} · Growth {pct(row.stars_growth_pct == null ? null : row.stars_growth_pct / 100)}
                {row.trend && ` · ${observationWindowLabel(row.trend.window, row.trend.window_days)}`}
              </div>
            </li>
          ))}
        </ul>
      </section>}
      {developers > 0 && <section className="card">
        <header className="card-header"><h2>Emerging developers · {plain(data.developers.emerging_count)}</h2><Link to="/developers">View all →</Link></header>
        <div className="card-body">{data.developers.emerging.length === 0 ? "No emerging developers yet." :
          data.developers.emerging.map(dev => <div key={dev.login} className="repo-title">
            <Identicon kind="DEVELOPER" id={dev.login} size={28} />
            <Link to={`/developers/${dev.login}`}>{dev.login}</Link>
            <ConfidenceBar value={dev.emerging.confidence_score} level={dev.emerging.confidence_level} />
            <small>{compact(dev.followers)} followers · {dev.emerging.label}</small>
          </div>)}</div>
      </section>}
    </div>
  );
}
