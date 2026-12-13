import { useI18n } from "../lib/language";
import { Identicon } from "../components/Identicon";
import { pageOffset } from "../lib/catalog";
import { Mark } from "../components/IdenticonField";
import { Link, useSearchParams } from "react-router-dom";
import { EmptyState, ErrorState, Loading } from "../components/basic";
import { ConfidenceBar } from "../components/confidence";
import { Pager } from "../components/Pager";
import { listDevelopers } from "../lib/endpoints";
import { useAsync } from "../lib/useAsync";

const LIMIT = 40;

export function DevelopersPage() {
  const { t, label, score, dateTime } = useI18n();
  const [params, setParams] = useSearchParams();
  const offset = pageOffset(params.get("offset"));
  const { data, loading, error, reload } = useAsync(["developers", offset], () =>
    listDevelopers({ limit: LIMIT, offset, sort: "relevance" }),
  );

  if (loading) return <Loading label={t("Loading developers…")} />;
  if (error) return <ErrorState error={error} onRetry={reload} />;
  if (!data) return <EmptyState>{t("No data yet.")}</EmptyState>;

  return (
    <div>
      <header className="page-head">
        <div>
          <h1>{t("Developers")}</h1>
          <p>{t("Tracked developers with relevance, activity, ecosystem and emerging classification.")}</p>
        </div>
      </header>

      {data.items.length === 0 ? (
        <div className="card blank">
          <Mark name="developers" size={40} />
          <h2>{data.total ? t("No developers on this page") : t("No developer observations yet")}</h2>
          <p>{data.total ? t("Try the first page.") : t("Developer observations are not collected in this sample yet. Project tags and push dates cannot identify contributors.")}</p>
          <div className="actions">
            {data.total > 0 && <Link className="button" to="/developers">{t("First page")}</Link>}
            <Link className="button primary" to="/topics">{t("Browse topics")}</Link>
            <Link className="button" to="/ecosystem">{t("Explore map →")}</Link>
          </div>
        </div>
      ) : (
        <section className="card">
          <div className="table-scroll"><table className="data">
            <thead>
              <tr>
                <th>{t("Developer")}</th>
                <th>{t("Relevance")}</th>
                <th>{t("Activity")}</th>
                <th>{t("Ecosystem")}</th>
                <th>{t("Class")}</th>
                <th>{t("Confidence")}</th>
                <th>{t("First seen")}</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((dev) => (
                <tr key={dev.login}>
                  <td>
                    <Identicon kind="DEVELOPER" id={dev.login} /> <Link to={`/developers/${dev.login}`}>{dev.login}</Link>
                    {dev.name ? <span className="muted"> · {dev.name}</span> : null}
                  </td>
                  <td>{dev.relevance == null ? "—" : score(dev.relevance)}</td>
                  <td>{label(dev.activity?.label)}</td>
                  <td>{label(dev.ecosystem?.label)}</td>
                  <td>{label(dev.emerging.label)}</td>
                  <td>
                    <ConfidenceBar value={dev.emerging.confidence_score} level={dev.emerging.confidence_level} />
                  </td>
                  <td>{dateTime(dev.first_seen_at)}</td>
                </tr>
              ))}
            </tbody>
          </table></div>
          <div className="card-body">
            <Pager
              offset={data.offset}
              limit={data.limit}
              total={data.total}
              onPage={n => setParams(n ? { offset: String(n) } : {})}
            />
          </div>
        </section>
      )}
    </div>
  );
}