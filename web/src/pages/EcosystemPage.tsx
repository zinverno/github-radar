import { useI18n } from "../lib/language";
import { useState } from "react";
import { Link } from "react-router-dom";
import { EmptyState, ErrorState, Loading } from "../components/basic";
import { EcoGraph } from "../components/EcoGraph";
import { ecosystemReport, graphEdges, graphNodes } from "../lib/endpoints";
import { indexGraph, nodeKey } from "../lib/graph";
import { Pager } from "../components/Pager";
import type { ConnectedComponent } from "../lib/types";
import { useAsync } from "../lib/useAsync";

function Members({ component }: { component: ConnectedComponent }) {
  const { t } = useI18n();
  const [query, setQuery] = useState("");
  const [offset, setOffset] = useState(0);
  const items = [
    ...component.repository_full_names.map(name => ({ name, link: `/repositories/${name}` })),
    ...component.topic_names.map(name => ({ name, link: `/topics/${encodeURIComponent(name)}` })),
    ...component.developer_logins.map(name => ({ name, link: `/developers/${encodeURIComponent(name)}` })),
  ].filter(row => row.name.toLowerCase().includes(query.trim().toLowerCase()));
  return <div className="card-body">
    <input type="search" aria-label={t("Find a member")} placeholder={t("Find a member…")} value={query}
      onChange={event => { setOffset(0); setQuery(event.target.value); }} />
    <ul className="plain-list member-list">
      {items.slice(offset, offset + 10).map(row => <li key={row.link}><Link to={row.link}>{row.name}</Link></li>)}
    </ul>
    <Pager offset={offset} total={items.length} limit={10} onPage={setOffset} />
  </div>;
}

export function EcosystemPage() {
  const { t, ru, word, plain, score } = useI18n();
  const [members, setMembers] = useState(false);
  const { data, loading, error, reload } = useAsync("ecosystem", async () => {
    // A cold tab can also fetch fonts, the icon and capabilities. Stage both
    // complete page streams to stay within the public server's socket budget.
    const report = await ecosystemReport("7d");
    const nodes = await graphNodes(null, report.revision);
    const edges = await graphEdges(report.revision);
    const graph = indexGraph(nodes, edges);
    const counts = report.node_counts;
    const kinds = report.edge_counts;
    if (graph.byKey.size !== nodes.length || counts.developers + counts.repositories + counts.topics !== nodes.length ||
      (kinds && kinds.owns + kinds.contributes_to + kinds.tagged_with !== edges.length) ||
      edges.some(edge => !graph.byKey.has(nodeKey(edge.source)) || !graph.byKey.has(nodeKey(edge.target)))) {
      throw new Error("Incomplete graph. Retry to load all nodes and relationships.");
    }
    return { report, graph };
  });

  if (error) return <ErrorState title={t("Could not load ecosystem")} error={error} onRetry={reload} />;
  if (loading || !data) return <Loading label={t("Building ecosystem graph…")} />;
  const { report, graph } = data;

  return (
    <div>
      <header className="page-head">
        <div>
          <h1>{t("Ecosystem map")}</h1>
          <p>{t("Pick a node to inspect its connections. Focus there to explore the next neighborhood.")}</p>
        </div>
      </header>
      {graph.byKey.size > 0 ? (
        <EcoGraph graph={graph} hub={report.top_topic_centrality?.[0]} />
      ) : <EmptyState>{t("The graph is empty. No nodes have been observed yet.")}</EmptyState>}
      <p className="dataset-summary">{plain(graph.byKey.size)} {ru ? word(graph.byKey.size, "nodes") : "nodes in dataset"} · {plain(report.node_counts.repositories)} {word(report.node_counts.repositories, "projects")}
        {" · "}{plain(report.node_counts.topics)} {word(report.node_counts.topics, "topics")} · {plain(report.node_counts.developers)} {ru ? word(report.node_counts.developers, "developers") : "observed developers"}
        {" · "}{plain(graph.edges.length)} {word(graph.edges.length, "links")} · {plain(report.component_count)} {ru ? word(report.component_count, "components") : "connected components"}</p>

      {report.largest_component && (
        <details className="card" onToggle={event => setMembers(event.currentTarget.open)}>
          <summary className="card-header">{t("Largest connected component ·")} {plain(report.largest_component.node_count)} {ru ? word(report.largest_component.node_count, "nodes") : "nodes connected in this sample"}</summary>
          {members && <Members component={report.largest_component} />}
        </details>
      )}

      {report.top_developer_centrality.length > 0 && (
        <section className="card">
          <header className="card-header">
            <h2>{t("Most central developers")}</h2>
          </header>
          <div className="table-scroll"><table className="data">
            <thead>
              <tr>
                <th>{t("Login")}</th>
                <th>{t("Degree")}</th>
                <th>{t("Weighted")}</th>
              </tr>
            </thead>
            <tbody>
              {report.top_developer_centrality.map((centrality) => (
                <tr key={centrality.label}>
                  <td>
                    <Link to={`/developers/${centrality.label}`}>{centrality.label}</Link>
                  </td>
                  <td>{plain(centrality.degree)}</td>
                  <td>{score(centrality.weighted_degree)}</td>
                </tr>
              ))}
            </tbody>
          </table></div>
        </section>
      )}
    </div>
  );
}