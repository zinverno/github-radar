import { Link, useSearchParams } from "react-router-dom";
import { EmptyState, ErrorState, Loading } from "../components/basic";
import { Identicon } from "../components/Identicon";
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
      <header className="page-head catalog-head"><div><h1>Topics</h1>
        <p>{plain(data.total)} topics · Ordered by project count.</p></div>
        <Link className="button" to="/ecosystem">Explore map →</Link>
      </header>
      {!data.items.length ? <EmptyState>{!data.total ? "No topics observed yet." :
        <button className="button" onClick={() => update("offset", "")}>Return to the first page</button>}</EmptyState> : <>
        <div className="local-filters topic-filters">
          <label className="query">Filter this page
            <input type="search" aria-label="Filter topics on this page" placeholder="Topic name…" value={filter}
              onChange={e => update("filter", e.target.value)} />
          </label>
          <label>Order this page
            <select aria-label="Order topics on this page" value={alphabetical ? "name" : ""}
              onChange={e => update("order", e.target.value)}>
              <option value="">Project count</option><option value="name">Name · A–Z</option>
            </select>
          </label>
          <small>{items.length} of {data.items.length} on this page</small>
          {(filter || alphabetical) && <button className="reset" onClick={() => {
            const next = new URLSearchParams(params);
            next.delete("filter");
            next.delete("order");
            setParams(next);
          }}>Reset filters</button>}
        </div>
        {items.length > 0 ? <ul className="topic-grid plain-list">
          {items.map(topic => (
            <li key={topic.name}><Link className="topic-tile" to={`/topics/${encodeURIComponent(topic.name)}`}>
              <Identicon kind="TOPIC" id={topic.name} size={36} />
              <span><strong>{topic.name}</strong><small>{plain(topic.repository_count)} {topic.repository_count === 1 ? "project" : "projects"}</small></span>
              <span aria-hidden="true">›</span>
            </Link></li>
          ))}
        </ul> : <EmptyState>No matches on this page. Use catalog search above to search all topics.</EmptyState>}
        <Pager offset={data.offset} total={data.total} limit={data.limit} onPage={n => update("offset", n ? String(n) : "")} />
      </>}
    </div>
  );
}
