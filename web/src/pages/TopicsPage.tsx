import { Link, useSearchParams } from "react-router-dom";
import { EmptyState, ErrorState, Loading } from "../components/basic";
import { Pager } from "../components/Pager";
import { listTopics } from "../lib/endpoints";
import { plain } from "../lib/format";
import { useAsync } from "../lib/useAsync";

const LIMIT = 40;

export function TopicsPage() {
  const [params, setParams] = useSearchParams();
  const raw = Number(params.get("offset"));
  const offset = Number.isSafeInteger(raw) && raw > 0 ? raw : 0;
  const { data, loading, error, reload } = useAsync(["topics", offset], () =>
    listTopics(LIMIT, offset),
  );

  function changePage(next: number) {
    const query = new URLSearchParams(params);
    if (next > 0) query.set("offset", String(next));
    else query.delete("offset");
    setParams(query);
  }

  if (loading) return <Loading label="Loading topics…" />;
  if (error) return <ErrorState error={error} onRetry={reload} />;
  if (!data) return <EmptyState>No data yet.</EmptyState>;

  return (
    <div>
      <header className="page-head">
        <div>
          <h1>Topics</h1>
          <p>The vocabulary of the tracked dataset, ordered by coverage.</p>
        </div>
      </header>

      {data.items.length === 0 ? (
        <EmptyState>
          {data.total === 0 ? "No topics observed yet." : (
            <button type="button" className="button" onClick={() => changePage(0)}>
              Return to the first page
            </button>
          )}
        </EmptyState>
      ) : (
        <section className="card">
          <div className="table-scroll"><table className="data">
            <thead>
              <tr>
                <th>Topic</th>
                <th>Repositories</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((topic) => (
                <tr key={topic.name}>
                  <td>
                    <Link to={`/topics/${encodeURIComponent(topic.name)}`}>{topic.name}</Link>
                  </td>
                  <td>{plain(topic.repository_count)}</td>
                </tr>
              ))}
            </tbody>
          </table></div>
          <div className="card-body">
            <Pager
              offset={data.offset}
              limit={data.limit}
              total={data.total}
              onPage={changePage}
            />
          </div>
        </section>
      )}
    </div>
  );
}