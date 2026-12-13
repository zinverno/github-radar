import { Identicon } from "../components/Identicon";
import { pageOffset } from "../lib/catalog";
import { Mark } from "../components/IdenticonField";
import { Link, useSearchParams } from "react-router-dom";
import { EmptyState, ErrorState, Loading } from "../components/basic";
import { ConfidenceBar } from "../components/confidence";
import { Pager } from "../components/Pager";
import { listDevelopers } from "../lib/endpoints";
import { dateTime, score } from "../lib/format";
import { useAsync } from "../lib/useAsync";

const LIMIT = 40;

export function DevelopersPage() {
  const [params, setParams] = useSearchParams();
  const offset = pageOffset(params.get("offset"));
  const { data, loading, error, reload } = useAsync(["developers", offset], () =>
    listDevelopers({ limit: LIMIT, offset, sort: "relevance" }),
  );

  if (loading) return <Loading label="Loading developers…" />;
  if (error) return <ErrorState error={error} onRetry={reload} />;
  if (!data) return <EmptyState>No data yet.</EmptyState>;

  return (
    <div>
      <header className="page-head">
        <div>
          <h1>Developers</h1>
          <p>Tracked developers with relevance, activity, ecosystem and emerging classification.</p>
        </div>
      </header>

      {data.items.length === 0 ? (
        <div className="card blank">
          <Mark name="developers" size={40} />
          <h2>{data.total ? "No developers on this page" : "No developer observations yet"}</h2>
          <p>{data.total ? "Try the first page." : "Developer observations are not collected in this sample yet. Project tags and push dates cannot identify contributors."}</p>
          <div className="actions">
            {data.total > 0 && <Link className="button" to="/developers">First page</Link>}
            <Link className="button primary" to="/topics">Browse topics</Link>
            <Link className="button" to="/ecosystem">Explore map →</Link>
          </div>
        </div>
      ) : (
        <section className="card">
          <div className="table-scroll"><table className="data">
            <thead>
              <tr>
                <th>Developer</th>
                <th>Relevance</th>
                <th>Activity</th>
                <th>Ecosystem</th>
                <th>Class</th>
                <th>Confidence</th>
                <th>First seen</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((dev) => (
                <tr key={dev.login}>
                  <td>
                    <Identicon seed={`DEVELOPER:${dev.login}`} /> <Link to={`/developers/${dev.login}`}>{dev.login}</Link>
                    {dev.name ? <span className="muted"> · {dev.name}</span> : null}
                  </td>
                  <td>{dev.relevance == null ? "—" : score(dev.relevance)}</td>
                  <td>{dev.activity?.label ?? "—"}</td>
                  <td>{dev.ecosystem?.label ?? "—"}</td>
                  <td>{dev.emerging.label}</td>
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