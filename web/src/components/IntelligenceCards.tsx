import { useI18n } from "../lib/language";
import { Link } from "react-router-dom";
import type { ExploreBody, RepositoryDetail } from "../lib/types";
import { Mark } from "./IdenticonField";
import { sharedLink } from "../lib/catalog";

function Stamp({ value }: { value: string | null }) {
  const { t, ru, preciseTime } = useI18n();
  if (!value) return <>{t("Time unavailable")}</>;
  // SQLite can return implicit UTC, PostgreSQL an explicit session offset.
  const date = new Date(/(Z|[+-]\d\d:\d\d)$/.test(value) ? value : value + "Z");
  if (!Number.isFinite(date.getTime())) return <>{t("Time unavailable")}</>;
  return <time dateTime={value} title={value}>
    {ru ? preciseTime(value) : date.toISOString().slice(0, 19).replace("T", " ") + " UTC"}
  </time>;
}

function Topic({ name }: { name: string }) {
  return <Link to={`/topics/${encodeURIComponent(name)}`}>{name}</Link>;
}

export function ExploreSignals({ data }: { data: ExploreBody }) {
  const { t, ru, word, plain } = useI18n();
  const { topic_hub: hub, recent_push: push, tracked_repositories: total } = data;
  if (!total || (!hub && !push)) return null;
  const pair = hub?.intersection;
  return (
    <section className="signal-group" aria-labelledby="signals-title">
      <header className="section-title">
        <h2 id="signals-title">{t("Repository signals")}</h2>
        <span className="muted">
          {data.freshness.newest_observation_at
            ? <>{t("Observed ·")} <Stamp value={data.reference_time} /></>
            : t("No observation time available")}
        </span>
      </header>
      <div className="signal-cards">
        {hub && (
          <article className="card signal-card">
            <h3 className="signal-label"><Mark name="map" />{t("Ecosystem hub")}</h3>
            <div className="signal-name"><Topic name={hub.topic} /> <em>{plain(hub.degree)}</em></div>

            <p className="muted">{ru
              ? `Связанные темы · Тег есть у ${plain(hub.repositories)} из ${plain(total)} проектов.`
              : `Connected topics · ${plain(hub.repositories)} of ${plain(total)} projects carry this tag.`}</p>
            <details>
              <summary>{t("How the hub is selected")}</summary>
              {t("The graph orders topics by total co-occurrences. Each other tag on a repository with this topic counts once. The count above shows distinct topics.")}
            </details>
            <Link className="signal-link" to={`/topics/${encodeURIComponent(hub.topic)}`}>{ru ? "К теме" : t("Explore")} {hub.topic} <span>→</span></Link>
          </article>
        )}
        {hub && pair && (
          <article className="card signal-card">
            <h3 className="signal-label"><Mark name="bridges" />{t("Technology intersection")}</h3>
            <div className="signal-name">
              <Topic name={hub.topic} /> <span className="muted">×</span> <Topic name={pair.topic} />
            </div>

            <p className="muted"><strong>{plain(pair.shared_repositories)}</strong> {word(pair.shared_repositories, "shared")} · {ru ? "Теги не доказывают совместную работу." : "Tags alone do not prove collaboration."}</p>
            <details>
              <summary>{t("Repository examples")}</summary>
              <ul className="plain-list">
                {pair.examples.map(name => <li key={name}><Link to={`/repositories/${name}`}>{name}</Link></li>)}
              </ul>
            </details>
            <Link className="signal-link" to={sharedLink(hub.topic, pair.topic)}>{t("See shared projects")} <span>→</span></Link>
          </article>
        )}
        {push && (
          <article className="card signal-card">
            <h3 className="signal-label"><Mark name="discover" />{t("Recorded activity")}</h3>
            <div className="signal-name">
              {plain(push.in_window)}<em> / {plain(push.known)}</em>
            </div>
            <p className="muted">{ru
              ? `Проекты с известной датой отправки изменений, обновлённые за ${data.window_days} дн.`
              : `Projects with known push dates that had a push in the ${data.window_days}d window.`}</p>
            <details>
              <summary>{t("Push coverage")}</summary>
              <p>{plain(push.known)} {t("of")} {plain(total)} {t("with valid dates. From")} <Stamp value={push.start} /> {t("to")} <Stamp value={push.end} />.</p>
              {t("Latest push ·")} <Stamp value={push.pushed_at} />{t(". Snapshot taken")} <Stamp value={push.captured_at} />{t(". A push timestamp cannot identify a contributor.")}
            </details>
            <Link className="signal-link" to={`/repositories/${push.full_name}`}>{push.full_name}<span aria-hidden="true">→</span></Link>
          </article>
        )}
      </div>
    </section>
  );
}

export function ObservationCard({ data }: { data: RepositoryDetail }) {
  const { t, word, plain, signed, pct, observationWindowLabel } = useI18n();
  const { metrics } = data;
  const delta = metrics.stars_7d;
  const measured = metrics.snapshot_count >= 2 && delta?.available && delta.delta != null &&
    delta.base_value != null && delta.current_value != null &&
    delta.window.start && delta.window.end && (delta.window.span_days ?? 0) > 0;
  const change = measured ? delta : null;
  return (
    <section className="card signal-card observation-card" aria-labelledby="observation-title">
      <div>
        <h2 id="observation-title" className="observation-title">
          {change ? t("Observed star change") : t("Insufficient evidence")}
        </h2>
        {change ? (
          <>
            <p><strong>{signed(change.delta)} {word(change.delta, "stars")}</strong>
              {change.base_value !== 0 && change.growth_pct != null && <> · {pct(change.growth_pct / 100)}</>}
            </p>
            <p className="muted">{observationWindowLabel(change.window, change.window_days)}</p>
            <p className="muted"><Stamp value={change.window.start} /> → <Stamp value={change.window.end} /></p>
          </>
        ) : (
          <>
            <p><strong>{t("Star growth unavailable")}</strong></p>
            <p className="muted">{plain(metrics.snapshot_count)} {word(metrics.snapshot_count, "snapshots")} {t("· 7d requested")}</p>
            {metrics.latest_captured_at && <p className="muted">{t("Latest ·")} <Stamp value={metrics.latest_captured_at} /></p>}
          </>
        )}
      </div>
      <div>
        <p className="signal-reading">{t("How to read this")}</p>
        <p>{!change ? t("Star growth needs two observations with comparable counts.")
          : change.window.complete ? t("The selected snapshots cover the requested window.")
          : t("Only the measured interval is shown. Coverage of the requested window is partial.")}
          {change?.base_value === 0 && t(" Percentage change is undefined from zero.")}
        </p>
        <a href="#observations">{t("View snapshot evidence ↓")}</a>
      </div>
    </section>
  );
}

export function SnapshotEvidence({ data }: { data: RepositoryDetail }) {
  const { t, word, plain } = useI18n();
  const { latest_counts, latest_captured_at, latest_pushed_at, stars_7d } = data.metrics;
  return (
    <section id="observations" className="card span-all" tabIndex={-1}>
      <header className="card-header"><h2>{t("Snapshot evidence")}</h2></header>
      <div className="card-body">
        {stars_7d?.available && stars_7d.window.start && (
          <p>{t("Baseline ·")} <Stamp value={stars_7d.window.start} /> · {plain(stars_7d.base_value)} {word(stars_7d.base_value, "stars")}</p>
        )}
        {latest_captured_at ? (
          <p>{t("Latest ·")} <Stamp value={latest_captured_at} /> · {plain(latest_counts.stars)} {word(latest_counts.stars, "stars")} · {plain(latest_counts.forks)} {word(latest_counts.forks, "forks")}</p>
        ) : <p>{t("No stored snapshots.")}</p>}
        {latest_captured_at && latest_pushed_at && Date.parse(latest_pushed_at) <= Date.parse(latest_captured_at) && (
          <p>{t("Last push recorded in this snapshot ·")} <Stamp value={latest_pushed_at} /></p>
        )}
      </div>
    </section>
  );
}
