import { useI18n } from "../lib/language";
import { Identicon } from "../components/Identicon";
import { mapLink } from "../lib/catalog";
import { Link, useParams } from "react-router-dom";
import { EmptyState, ErrorState, Loading } from "../components/basic";
import { ConfidenceBar } from "../components/confidence";
import { LevelTag, Property } from "../components/misc";
import { developerDetail } from "../lib/endpoints";
import { useAsync } from "../lib/useAsync";

export function DeveloperDetailPage() {
  const { t, label, explain, plain, compact, score, dateOnly } = useI18n();
  const { login = "" } = useParams();
  const { data, loading, error, reload } = useAsync(["developer", login], () =>
    developerDetail(login, "7d"),
  );

  if (loading) return <Loading label={t("Loading developer…")} />;
  if (error) return <ErrorState error={error} onRetry={reload} />;
  if (!data) return <EmptyState>{t("No data.")}</EmptyState>;

  const graph = data.graph;
  const coContributors = graph?.co_contributors ?? [];

  return (
    <div>
      <header className="page-head">
        <div>
          <h1 className="identity"><Identicon kind="DEVELOPER" id={data.login} size={44} />{data.login}</h1>
          <p>
            {data.name ?? t("no display name")} {t("· followers")} {compact(data.followers)} {t("· first seen")}{" "}
            {dateOnly(data.first_seen_at)}
          </p>
        </div>
        <div className="card-action">
          {graph && <Link className="button" to={mapLink("DEVELOPER", graph.reach.developer_id)}>{t("View on map →")}</Link>}
          <span className="pill pill-confidence">{label(data.emerging.label)}</span>
          <ConfidenceBar value={data.emerging.confidence_score} level={data.emerging.confidence_level} />
        </div>
      </header>

      <section className="grid">
        <section className="card">
          <header className="card-header">
            <h2>{t("Signals")}</h2>
          </header>
          <div className="card-body">
            <Property label={t("Relevance")}>
              {data.relevance == null ? null : score(data.relevance)}
            </Property>
            <Property label={t("Activity")}>{label(data.activity?.label)}</Property>
            <Property label={t("Ecosystem")}>{label(data.ecosystem?.label)}</Property>
            <Property label={t("Emerging explanation")}>{explain(data.emerging.explanation)}</Property>
            <Property label={t("Associated repositories")}>
              {plain(data.associated_repositories.length)}
            </Property>
            <Property label={t("Languages")}>
              {data.languages.length > 0 ? data.languages.join(", ") : "—"}
            </Property>
          </div>
        </section>

        <section className="card">
          <header className="card-header">
            <h2>{t("Public contacts")}</h2>
          </header>
          <div className="card-body">
            <Property label={t("Github")}>
              {data.public_contacts.github ? data.public_contacts.github : "—"}
            </Property>
            <Property label={t("Email")}>{data.public_contacts.public_email ?? "—"}</Property>
            <Property label={t("Website")}>{data.public_contacts.website ?? "—"}</Property>
            <Property label="Twitter">{data.public_contacts.twitter ?? "—"}</Property>
          </div>
        </section>
      </section>

      {data.topic_relevances.length > 0 && (
        <section className="card">
          <header className="card-header">
            <h2>{t("Topic relevance")}</h2>
          </header>
          <div className="table-scroll"><table className="data">
            <thead>
              <tr>
                <th>{t("Topic")}</th>
                <th>{t("Score")}</th>
                <th>{t("Confidence")}</th>
                <th>{t("Repos")}</th>
              </tr>
            </thead>
            <tbody>
              {data.topic_relevances.map((relevance) => (
                <tr key={relevance.topic}>
                  <td>{relevance.topic}</td>
                  <td>{relevance.score == null ? "—" : score(relevance.score)}</td>
                  <td>
                    <ConfidenceBar value={relevance.confidence_score} level={relevance.confidence_level} />
                  </td>
                  <td>{plain(relevance.repo_count)}</td>
                </tr>
              ))}
            </tbody>
          </table></div>
        </section>
      )}

      {coContributors.length > 0 && (
        <section className="card">
          <header className="card-header">
            <h2>{t("Co-contributors")}</h2>
          </header>
          <div className="table-scroll"><table className="data">
            <thead>
              <tr>
                <th>{t("Developer")}</th>
                <th>{t("Relationship")}</th>
                <th>{t("Shared repos")}</th>
                <th>{t("Strength")}</th>
                <th>{t("Confidence")}</th>
              </tr>
            </thead>
            <tbody>
              {coContributors.map((relation) => (
                <tr key={relation.login}>
                  <td>{relation.login}</td>
                  <td>{label(relation.relationship)}</td>
                  <td>{plain(relation.shared_repository_count)}</td>
                  <td>{score(relation.strength)}</td>
                  <td>
                    <LevelTag level={relation.confidence.level} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table></div>
        </section>
      )}

      {graph?.bridge && (
        <section className="card">
          <header className="card-header">
            <h2>{t("Bridge signal")}</h2>
            <span className="muted">{t("score")} {score(graph.bridge.bridge_score)}</span>
          </header>
          <div className="card-body">
            <Property label={t("Meaningful memberships")}>
              {plain(graph.bridge.meaningful_topic_memberships)}
            </Property>
            <Property label={t("Distinct supporting repos")}>
              {plain(graph.bridge.distinct_supporting_repositories)}
            </Property>
            {graph.bridge.topic_evidence.length ? (
              <Property label={t("Topic evidence")}>
                {graph.bridge.topic_evidence.map((evidence) => evidence.topic).join(", ")}
              </Property>
            ) : null}
          </div>
        </section>
      )}
    </div>
  );
}