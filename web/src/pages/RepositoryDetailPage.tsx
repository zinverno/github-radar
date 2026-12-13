import { useI18n } from "../lib/language";
import { Link, useParams } from "react-router-dom";
import { EmptyState, ErrorState, Loading } from "../components/basic";
import { ObservationCard, SnapshotEvidence } from "../components/IntelligenceCards";
import { TrendBadge } from "../components/confidence";
import { Identicon } from "../components/Identicon";
import { mapLink } from "../lib/catalog";
import { ExternalLink, LevelTag, Property, Tag } from "../components/misc";
import { StaleBadge } from "../components/StaleBadge";
import { repositoryDetail } from "../lib/endpoints";
import { TREND_CLASS_NEW } from "../lib/trends";
import { useAsync } from "../lib/useAsync";

export function RepositoryDetailPage() {
  const { t, ru, label, explain, word, plain, score, pct, dateTime, observationWindowLabel } = useI18n();
  const { owner = "", name = "" } = useParams();
  const fullName = `${owner}/${name}`;
  const { data, loading, error, reload } = useAsync(
    ["repository-detail", fullName],
    () => repositoryDetail(fullName, "7d"),
  );

  if (loading) return <Loading label={t("Loading repository…")} />;
  if (error) return <ErrorState error={error} onRetry={reload} />;
  if (!data) return <EmptyState>{t("No data.")}</EmptyState>;

  const metrics = data.metrics;
  const related = data.graph?.related_repositories ?? [];
  const bridge = data.bridge;

  return (
    <div>
      <header className="page-head">
        <div className="identity"><Identicon kind="REPOSITORY" id={data.id ?? data.full_name} size={52} />
          <div><h1>{data.full_name}</h1>
            <p>{data.primary_language && `${data.primary_language} · `}
              <span className="count"><strong>★ {plain(metrics.latest_counts.stars)}</strong> {word(metrics.latest_counts.stars, "stars")}</span>
              {" · "}<span className="count"><strong>{plain(metrics.latest_counts.forks)}</strong> {word(metrics.latest_counts.forks, "forks")}</span></p>
          </div>
        </div>
        <div className="card-action">
          <ExternalLink href={`https://github.com/${data.full_name}`}>{t("Open on GitHub")}</ExternalLink>
          <Link className="button primary" to={mapLink("REPOSITORY", data.id)}>{t("View on map →")}</Link>
        </div>
      </header>
      <section className="grid grid-overview">
        <section className="card">
          <header className="card-header">
            <h2>{t("What we know")}</h2>
            <div className="card-action">
              {data.trend && data.trend.trend !== TREND_CLASS_NEW && <TrendBadge {...data.trend} />}
              {data.stale_days != null && data.stale_days > 0 && <StaleBadge days={data.stale_days} />}
              {data.confidence && (
                <small>{t("Confidence ·")} {label(data.confidence.level).toLowerCase()}</small>
              )}
            </div>
          </header>
          <div className="card-body">
            {data.description && <p>{data.description}</p>}
            <Property label={t("Homepage")}>
              {data.homepage && /^https?:\/\//i.test(data.homepage) ? (
                <ExternalLink href={data.homepage}>{data.homepage}</ExternalLink>
              ) : null}
            </Property>
            <Property label={t("Topics")}>
              {data.topics.map((topic) => (
                <Tag key={topic} href={`/topics/${encodeURIComponent(topic)}`}>
                  {topic}
                </Tag>
              ))}
            </Property>
            <Property label={t("Flags")}>
              {[
                data.flags.fork && t("fork"),
                data.flags.archived && t("archived"),
                data.flags.template && t("template"),
              ]
                .filter(Boolean)
                .join(", ") || t("none")}
            </Property>
            <Property label={data.first_seen_at === data.last_seen_at ? t("Seen") : t("First / last seen")}>
              {data.first_seen_at !== data.last_seen_at && `${dateTime(data.first_seen_at)} → `}{dateTime(data.last_seen_at)}
            </Property>
            <Property label={t("Snapshots")}>{plain(data.snapshot_count)}</Property>
            {data.stale_days != null && data.stale_days > 0 && (
              <p className="muted">
                {ru
                  ? `Последний снимок сделан ${data.stale_days} ${word(data.stale_days, "days")} назад. Сигналы могли устареть.`
                  : `Dataset last observed ${data.stale_days} ${word(data.stale_days, "days")} ago — signals above may be outdated.`}
              </p>
            )}
          </div>
        </section>

        <ObservationCard data={data} />
        <SnapshotEvidence data={data} />
        <details className="card">
          <summary className="card-header">{t("Momentum & trend")}</summary>
          <div className="card-body">
            <Property label={t("Momentum")}>
              {data.momentum ? (
                <>
                  {score(data.momentum.score)} / {score(data.momentum.max_score)}
                </>
              ) : null}
            </Property>
            <Property label={t("Observed star growth")}>
              {pct(metrics.stars_7d?.growth_pct == null ? null : metrics.stars_7d.growth_pct / 100)}
            </Property>
            <Property label={t("Star delta (7d requested)")}>{data.stars_7d}</Property>
            <Property label={t("Star coverage (7d requested)")}>
              {observationWindowLabel(metrics.stars_7d?.window, 7)}
            </Property>
            <Property label={t("Star delta (30d requested)")}>{data.stars_30d}</Property>
            <Property label={t("Star coverage (30d requested)")}>
              {observationWindowLabel(metrics.stars_30d?.window, 30)}
            </Property>
            {data.trend?.trend === TREND_CLASS_NEW && <Property label={t("Trend")}><TrendBadge {...data.trend} /></Property>}
            <Property label={t("Trend explanation")}>{explain(data.trend?.explanation)}</Property>
            <Property label={t("Confidence")}>
              {data.confidence ? (
                <>
                  <LevelTag level={data.confidence.level} /> {score(data.confidence.score)}
                </>
              ) : null}
            </Property>
          </div>
        </details>

        <section className="card">
          <header className="card-header">
            <h2>{t("Contributors")}</h2>
          </header>
          {data.contributors.length === 0 ? (
            <div className="card-body">
              <EmptyState>{t("No contributors observed.")}</EmptyState>
            </div>
          ) : (
            <div className="table-scroll"><table className="data">
              <thead>
                <tr>
                  <th>{t("Login")}</th>
                  <th>{t("Contributions")}</th>
                  <th>{t("Last seen")}</th>
                </tr>
              </thead>
              <tbody>
                {data.contributors.map((contributor) => (
                  <tr key={contributor.login}>
                    <td>
                      <Link className="identity" to={`/developers/${contributor.login}`}>
                        <Identicon kind="DEVELOPER" id={contributor.login} />{contributor.login}
                      </Link>
                    </td>
                    <td>{plain(contributor.contributions)}</td>
                    <td>{dateTime(contributor.last_seen_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table></div>
          )}
        </section>
      </section>

      {related.length > 0 && (
        <section className="card">
          <header className="card-header">
            <h2>{t("Related repositories")}</h2>
          </header>
          <div className="card-body">
            <ul className="plain-list">
              {related.map((relationship) => (
                <li className="repo-list-item" key={relationship.full_name}>
                  <div className="repo-title">
                    <Identicon kind="REPOSITORY" id={relationship.repository_id} />
                    <Link to={`/repositories/${relationship.full_name}`} className="full-name">
                      {relationship.full_name}
                    </Link>
                    <span className="muted">{label(relationship.confidence.level)}</span>
                  </div>
                  <div className="repo-meta">
                    {t("shared developers")} {plain(relationship.shared_developer_count)} {t("· shared topics")}{" "}
                    {plain(relationship.shared_topic_count)} {t("· score")}{" "}
                    {score(relationship.relationship_score)}
                  </div>
                </li>
              ))}
            </ul>
          </div>
        </section>
      )}

      {bridge && data.contributors.length > 0 && bridge.cross_topic_contributors > 0 && (
        <section className="card">
          <header className="card-header">
            <h2>{t("Bridge signal")}</h2>
            <span className="muted">{t("score")} {score(bridge.bridge_score)}</span>
          </header>
          <div className="card-body">
            <p>{t("Tracked contributors associated with multiple topics.")}</p>
            <Property label={t("Confidence")}>
              <LevelTag level={bridge.confidence.level} /> {score(bridge.confidence.score)}
            </Property>
            <Property label={t("Cross-topic contributors")}>{bridge.cross_topic_contributors}</Property>
            <Property label={t("Cross-repository contributors")}>{bridge.cross_repository_contributors}</Property>
            {bridge.small_sample && (
              <p className="muted">{t("Small sample: treat this signal cautiously.")}</p>
            )}
          </div>
        </section>
      )}
    </div>
  );
}
