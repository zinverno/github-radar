import { Link, useSearchParams } from "react-router-dom";
import { EmptyState, ErrorState, Loading } from "../components/basic";
import { Mark } from "../components/IdenticonField";
import { Pager } from "../components/Pager";
import { listTopics } from "../lib/endpoints";
import { plain } from "../lib/format";
import { pageOffset } from "../lib/catalog";
import { useAsync } from "../lib/useAsync";

const LIMIT = 40;

export function TopicsPage() {
  const [params, setParams] = useSearchParams();
  const offset = pageOffset(params.get("offset"));
  const filter = params.get("filter") ?? "";
  const alphabetical = params.get("order") === "name";
  const { data, loading, error, reload } = useAsync(["topics", offset], () => listTopics(LIMIT, offset));
  function update(key: string, value: string) {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    setParams(next, { replace: key === "filter" });
  }
  if (loading) return <Loading label="Loading topics…" />;
  if (error) return <ErrorState error={error} onRetry={reload} />;
  if (!data) return <EmptyState>No data yet.</EmptyState>;

  const items = data.items.filter(t => t.name.toLowerCase().includes(filter.trim().toLowerCase()));
  if (alphabetical) items.sort((a, b) => a.name.localeCompare(b.name));
  return (
    <div>
      <header className="page-head"><div><h1>Topics</h1>
        <p>{plain(data.total)} tags on tracked projects, grouped into pages by project coverage.</p></div>
        <Link className="button" to="/ecosystem">Explore map →</Link>
      </header>
      {!data.items.length ? <EmptyState>{!data.total ? "No topics observed yet." :
        <button className="button" onClick={() => update("offset", "")}>Return to the first page</button>}</EmptyState> : <>
        <div className="local-filters">
          <input type="search" aria-label="Filter topics on this page" placeholder="Filter this page…" value={filter}
            onChange={e => update("filter", e.target.value)} />
          <select aria-label="Order topics on this page" value={alphabetical ? "name" : ""}
            onChange={e => update("order", e.target.value)}>
            <option value="">Project coverage</option><option value="name">A–Z on this page</option>
          </select>
          <small>{items.length} on this page</small>
        </div>
        {items.length > 0 ? <ul className="topic-grid plain-list">
          {items.map(topic => (
            <li key={topic.name}><Link className="topic-tile" to={`/topics/${encodeURIComponent(topic.name)}`}>
              <Mark name="topics" size={26} />
              <span><strong>{topic.name}</strong><small>{plain(topic.repository_count)} {topic.repository_count === 1 ? "project" : "projects"}</small></span>
              <span aria-hidden="true">›</span>
            </Link></li>
          ))}
        </ul> : <EmptyState>No matches on this page. Use catalog search above to search all topics.{" "}
          <button className="button" onClick={() => update("filter", "")}>Clear</button></EmptyState>}
        <Pager offset={data.offset} total={data.total} limit={data.limit} onPage={n => update("offset", n ? String(n) : "")} />
      </>}
    </div>
  );
}
