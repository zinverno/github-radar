import { Link } from "react-router-dom";
import { pct, plain, signed } from "../lib/format";
import { observationWindowLabel } from "../lib/trends";
import type { ExploreBody, RepositoryDetail } from "../lib/types";
import { Identicon } from "./Identicon";

function Stamp({ value }: { value: string | null }) {
  if (!value) return <>Time unavailable</>;
  // SQLite can return implicit UTC, PostgreSQL an explicit session offset.
  const date = new Date(/(Z|[+-]\d\d:\d\d)$/.test(value) ? value : value + "Z");
  if (!Number.isFinite(date.getTime())) return <>Time unavailable</>;
  return <time dateTime={value} title={value}>{date.toISOString().slice(0, 19).replace("T", " ")} UTC</time>;
}

function Topic({ name }: { name: string }) {
  return <Link to={`/topics/${encodeURIComponent(name)}`}>{name}</Link>;
}

export function ExploreSignals({ data }: { data: ExploreBody }) {
  const { topic_hub: hub, recent_push: push, tracked_repositories: total } = data;
  if (!total || (!hub && !push)) return null;
  const pair = hub?.intersection;
  return (
    <section className="signal-group" aria-labelledby="signals-title">
      <header>
        <h2 id="signals-title">Repository signals</h2>
        <span className="muted">
          {data.freshness.newest_observation_at
            ? <>Dataset reference · <Stamp value={data.reference_time} /></>
            : "No observation time available"}
        </span>
      </header>
      <div className="signal-cards">
        {hub && (
          <article className="card signal-card">
            <h3 className="signal-label"><span aria-hidden="true" />Ecosystem hub</h3>
            <div className="signal-name"><Topic name={hub.topic} /></div>
            <p><strong>{plain(hub.degree)}</strong> connected topics</p>
            <p className="muted">{plain(hub.repositories)} of {plain(total)} repositories carry this tag in the current graph.</p>
            <details>
              <summary>How the hub is selected</summary>
              The graph orders topics by total co-occurrences. Each other tag on a
              repository with this topic counts once. The count above shows distinct topics.
            </details>
          </article>
        )}
        {hub && pair && (
          <article className="card signal-card">
            <h3 className="signal-label"><span aria-hidden="true" />Technology intersection</h3>
            <div className="signal-name">
              <Topic name={hub.topic} /> <span className="muted">×</span> <Topic name={pair.topic} />
            </div>
            <p><strong>{plain(pair.shared_repositories)}</strong> shared repositories</p>
            <p className="muted">Of {plain(hub.repositories)} projects tagged {hub.topic}, {plain(pair.shared_repositories)} also carry the {pair.topic} tag.</p>
            <details>
              <summary>Repository examples</summary>
              <ul className="plain-list">
                {pair.examples.map(name => <li key={name}><Link to={`/repositories/${name}`}>{name}</Link></li>)}
              </ul>
              Shared tags alone cannot establish developer collaboration.
            </details>
          </article>
        )}
        {push && (
          <article className="card signal-card">
            <h3 className="signal-label"><span aria-hidden="true" />Latest push in the sample</h3>
            <div className="signal-name">
              <Identicon seed={push.full_name} size={22} />
              <Link to={`/repositories/${push.full_name}`}>{push.full_name}</Link>
            </div>
            <p><Stamp value={push.pushed_at} /></p>
            <p className="muted">{plain(push.in_window)} of {plain(push.known)} projects with known push dates had a push in the {data.window_days}d window.</p>
            <details>
              <summary>Push coverage</summary>
              <p>{plain(push.known)} of {plain(total)} with valid dates. From <Stamp value={push.start} /> to <Stamp value={push.end} />.</p>
              Snapshot taken <Stamp value={push.captured_at} />. A push timestamp cannot identify a contributor.
            </details>
          </article>
        )}
      </div>
    </section>
  );
}

export function ObservationCard({ data }: { data: RepositoryDetail }) {
  const { metrics } = data;
  const delta = metrics.stars_7d;
  const measured = metrics.snapshot_count >= 2 && delta?.available && delta.delta != null &&
    delta.base_value != null && delta.current_value != null &&
    delta.window.start && delta.window.end && (delta.window.span_days ?? 0) > 0;
  const change = measured ? delta : null;
  return (
    <section className="card signal-card observation-card" aria-labelledby="observation-title">
      <div>
        <h2 id="observation-title" className="signal-label">
          <span aria-hidden="true" />{change ? "Observed star change" : "Insufficient evidence"}
        </h2>
        {change ? (
          <>
            <p><strong>{signed(change.delta)} stars</strong>
              {change.base_value !== 0 && change.growth_pct != null && <> · {pct(change.growth_pct / 100)}</>}
            </p>
            <p className="muted">{observationWindowLabel(change.window, change.window_days)}</p>
            <p className="muted"><Stamp value={change.window.start} /> → <Stamp value={change.window.end} /></p>
          </>
        ) : (
          <>
            <p><strong>Star growth unavailable</strong></p>
            <p className="muted">{plain(metrics.snapshot_count)} {metrics.snapshot_count === 1 ? "snapshot" : "snapshots"} · 7d requested</p>
            {metrics.latest_captured_at && <p className="muted">Latest · <Stamp value={metrics.latest_captured_at} /></p>}
          </>
        )}
      </div>
      <div>
        <p className="signal-reading">How to read this</p>
        <p>{!change ? "Star growth needs two observations with comparable counts."
          : change.window.complete ? "The selected snapshots cover the requested window."
          : "Only the measured interval is shown. Coverage of the requested window is partial."}
          {change?.base_value === 0 && " Percentage change is undefined from zero."}
        </p>
        <a href="#observations">View snapshot evidence ↓</a>
      </div>
    </section>
  );
}

export function SnapshotEvidence({ data }: { data: RepositoryDetail }) {
  const { latest_counts, latest_captured_at, latest_pushed_at, stars_7d } = data.metrics;
  return (
    <section id="observations" className="card span-all" tabIndex={-1}>
      <header className="card-header"><h2>Snapshot evidence</h2></header>
      <div className="card-body">
        {stars_7d?.available && stars_7d.window.start && (
          <p>Baseline · <Stamp value={stars_7d.window.start} /> · {plain(stars_7d.base_value)} stars</p>
        )}
        {latest_captured_at ? (
          <p>Latest · <Stamp value={latest_captured_at} /> · {plain(latest_counts.stars)} stars · {plain(latest_counts.forks)} forks</p>
        ) : <p>No stored snapshots.</p>}
        {latest_captured_at && latest_pushed_at && Date.parse(latest_pushed_at) <= Date.parse(latest_captured_at) && (
          <p>Last push recorded in this snapshot · <Stamp value={latest_pushed_at} /></p>
        )}
      </div>
    </section>
  );
}
