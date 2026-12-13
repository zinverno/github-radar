import { useI18n } from "../lib/language";
import { Link, useSearchParams } from "react-router-dom";
import { Identicon } from "../components/Identicon";
import { Mark } from "../components/IdenticonField";
import { Pager } from "../components/Pager";
import { pageOffset, sharedLink } from "../lib/catalog";
import { ErrorState, Loading } from "../components/basic";
import { LevelTag } from "../components/misc";
import { bridges, crossTopicBridges } from "../lib/endpoints";
import type { DeveloperBridge, GraphConfidence } from "../lib/types";
import { useAsync } from "../lib/useAsync";

interface BridgeRowProps {
  login: string;
  bridgeScore: number;
  confidence: GraphConfidence;
  memberships?: number;
  supportingRepos?: number;
  topicLabels: string[];
  smallSample?: boolean;
}

function BridgeRow({
  login,
  bridgeScore,
  confidence,
  memberships,
  supportingRepos,
  topicLabels,
  smallSample = false,
}: BridgeRowProps) {
  const { t, ru, plain, score } = useI18n();
  return (
    <li className="repo-list-item">
      <div className="repo-title">
        <Identicon kind="DEVELOPER" id={login} />
        <Link to={`/developers/${login}`} className="full-name">
          {login}
        </Link>
        <LevelTag level={confidence.level} />
      </div>
      <div className="repo-meta">
        {t("bridge score")} {score(bridgeScore)}
        {memberships != null && (ru ? ` · тематических групп ${plain(memberships)}` : ` · ${plain(memberships)} topic memberships`)}
        {supportingRepos != null && (ru ? ` · проектов в подтверждение ${plain(supportingRepos)}` : ` · ${plain(supportingRepos)} supporting repos`)}
      </div>
      {topicLabels.length > 0 && (
        <div className="repo-meta">{t("spans:")} {topicLabels.join(", ")}</div>
      )}
      {smallSample ? <p className="muted">{t("Small sample.")}</p> : null}
    </li>
  );
}

function fromDeveloperBridge(bridge: DeveloperBridge): BridgeRowProps {
  return {
    login: bridge.login,
    bridgeScore: bridge.bridge_score,
    confidence: bridge.confidence,
    memberships: bridge.meaningful_topic_memberships,
    supportingRepos: bridge.distinct_supporting_repositories,
    topicLabels: bridge.topic_evidence.map((evidence) => evidence.topic),
    smallSample: bridge.small_sample,
  };
}

export function BridgesPage() {
  const { t, ru, plain, word, score } = useI18n();
  const [params, setParams] = useSearchParams();
  const topicA = params.get("a") ?? "";
  const topicB = params.get("b") ?? "";

  const offset = pageOffset(params.get("offset"));
  const { data, loading, error, reload } = useAsync(["bridges", offset], () =>
    bridges({ limit: 25, offset }),
  );
  const { data: cross, loading: crossLoading, error: crossError, reload: retryCross } = useAsync(
    ["cross-topic", topicA, topicB],
    () =>
      topicA && topicB ? crossTopicBridges({ topicA, topicB }) : Promise.resolve(null),
  );

  if (loading) return <Loading label={t("Loading bridges…")} />;
  if (error) return <ErrorState error={error} onRetry={reload} />;

  return (
    <div>
      <header className="page-head">
        <div>
          <h1>{t("Bridges")}</h1>
          <p>{t("Explore evidence of contributors working across topics.")}</p>
        </div>
      </header>

      {data && offset > 0 && !data.items.length ? <Link to="/bridges">{t("Return to first page")}</Link> : data && data.total === 0 ? (
        <div className="card blank">
          <Mark name="bridges" size={40} />
          <h2>{t("No developer bridges observed")}</h2>
          <p>{t("Identifying a bridge requires contributor evidence in both topics. Shared project tags alone cannot establish one.")}</p>
          <div className="actions"><Link className="button primary" to="/topics">{t("Browse topics")}</Link>
            <Link className="button" to="/ecosystem">{t("Explore map →")}</Link></div>
        </div>
      ) : (
        <section className="card">
          <header className="card-header">
            <h2>{t("Developer bridges")}</h2>
          </header>
          <ul className="plain-list card-body">
            {(data?.items ?? []).map((bridge) => (
              <BridgeRow key={`dev-${bridge.developer_id}`} {...fromDeveloperBridge(bridge)} />
            ))}
          </ul>
          {data && <Pager offset={offset} total={data.total} limit={data.limit} onPage={n => {
            const next = new URLSearchParams(params);
            if (n) next.set("offset", String(n)); else next.delete("offset");
            setParams(next);
          }} />}
        </section>
      )}

      <section className="card">
        <header className="card-header">
          <h2>{t("Cross-topic bridge report")}</h2>
        </header>
        <div className="card-body">
          <form
            key={params.toString()} className="toolbar"
            onSubmit={(event) => {
              event.preventDefault();
              const pair = new FormData(event.currentTarget);
              setParams({ a: String(pair.get("a")).trim(), b: String(pair.get("b")).trim() });
            }}
          >
            <label>
              {t("Topic A")}
              <input
                type="text"
                name="a" defaultValue={topicA} required
              />
            </label>
            <label>
              {t("Topic B")}
              <input
                type="text"
                name="b" defaultValue={topicB} required
              />
            </label>
            <button type="submit" className="button">{t("Compare topics")}</button>
          </form>
          {crossLoading ? <Loading label={t("Building cross-topic report…")} /> : null}
          {crossError ? <ErrorState error={crossError} onRetry={retryCross} /> : null}
          {!crossLoading && !crossError && cross && (
            <div>
              <p className="muted">
                {cross.topic_a} ↔ {cross.topic_b} · {plain(cross.distinct_bridging_developers)}{" "}
                {ru ? `${word(cross.distinct_bridging_developers, "developers")} в обеих темах` : "bridging developers observed"} {cross.distinct_bridging_developers > 0 && ` · ${ru ? "Средняя оценка" : "Average score"} ${score(cross.average_bridge_score)}`}
              </p>
              <Link to={sharedLink(cross.topic_a, cross.topic_b)}>{t("Check shared project tags →")}</Link>
              {cross.top_bridges.length === 0 ? (
                <p>
                  {t("No bridging developers with real evidence in both ecosystems yet.")}
                </p>
              ) : (
                <ul className="plain-list">
                  {cross.top_bridges.map((bridge) => (
                    <BridgeRow
                      key={`cross-${bridge.developer_id}`}
                      login={bridge.login}
                      bridgeScore={bridge.bridge_score}
                      confidence={bridge.confidence}
                      topicLabels={[cross.topic_a, cross.topic_b]}
                      smallSample={bridge.small_sample}
                    />
                  ))}
                </ul>
              )}
            </div>
          )}
        </div>
      </section>
    </div>
  );
}