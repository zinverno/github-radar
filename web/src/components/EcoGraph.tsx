import { useI18n } from "../lib/language";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { mapLink } from "../lib/catalog";
import {
  INITIAL_NEIGHBORS, MAX_VISIBLE, NODE_TYPES, neighborhood, nodeKey, projectNeighborhood,
  truncateLabel, type GraphIndex,
} from "../lib/graph";
import { IDENTITY_VIEW, panBy, zoomAt, type GraphView } from "../lib/graphView";
import type { Centrality, GraphNode } from "../lib/types";
import { Identicon } from "./Identicon";
import { Pager } from "./Pager";

const WIDTH = 760;
const HEIGHT = 510;
const PAN_STEP = 30;
const kinds = { REPOSITORY: "Project", TOPIC: "Topic", DEVELOPER: "Developer" } as const;
const pluralKinds = { REPOSITORY: "Projects", TOPIC: "Topics", DEVELOPER: "Developers" } as const;

function NodeIcon({ node, size, centered }: { node: GraphNode; size: number; centered?: boolean }) {
  return <Identicon kind={node.node_type} id={node.node_type === "REPOSITORY" ? node.node_id : node.label}
    size={size} centered={centered} />;
}

function detail(node: GraphNode) {
  switch (node.node_type) {
    case "REPOSITORY": return `/repositories/${node.label}`;
    case "DEVELOPER": return `/developers/${encodeURIComponent(node.label)}`;
    case "TOPIC": return `/topics/${encodeURIComponent(node.label)}`;
  }
}

// Twelve labeled positions. Denser rings keep full names in the list and inspector.
function position(index: number, total: number) {
  if (index === 0) return { x: WIDTH / 2, y: HEIGHT / 2 };
  const n = total - 1;
  const rings = n <= 12 ? [n] : n <= 30 ? [8, n - 8] : [8, 16, n - 24];
  let slot = index - 1;
  let ring = 0;
  while (slot >= rings[ring]!) slot -= rings[ring++]!;
  const angle = 2 * Math.PI * slot / rings[ring]! - Math.PI / 2;
  const radius = (ring + 1) / rings.length;
  return { x: WIDTH / 2 + 288 * radius * Math.cos(angle), y: HEIGHT / 2 + 191 * radius * Math.sin(angle) };
}

function Canvas({ graph, projection, selected, select }: {
  graph: GraphIndex;
  projection: ReturnType<typeof projectNeighborhood>;
  selected: string;
  select: (key: string) => void;
}) {
  const { t, label } = useI18n();
  const [view, setView] = useState<GraphView>(IDENTITY_VIEW);
  const [dragging, setDragging] = useState(false);
  const svgRef = useRef<SVGSVGElement>(null);
  const dragStart = useRef<{ clientX: number; clientY: number; view: GraphView } | null>(null);
  const { keys, edges } = projection;
  const points = useMemo(() => new Map(keys.map((key, i) => [key, position(i, keys.length)])), [keys]);
  const connected = graph.adjacent.get(selected);
  const zoom = (factor: number) => setView(current => zoomAt(current, factor, WIDTH / 2, HEIGHT / 2));

  // Wheel zoom must run as a native listener so preventDefault actually stops
  // the page from scrolling while zooming the viewport.
  useEffect(() => {
    const svg = svgRef.current;
    if (!svg) return;
    const onWheel = (event: WheelEvent) => {
      event.preventDefault();
      const rect = svg.getBoundingClientRect();
      const px = (event.clientX - rect.left) * (WIDTH / rect.width);
      const py = (event.clientY - rect.top) * (HEIGHT / rect.height);
      const factor = Math.pow(1.0015, -event.deltaY);
      setView((current) => zoomAt(current, factor, px, py));
    };
    svg.addEventListener("wheel", onWheel, { passive: false });
    return () => svg.removeEventListener("wheel", onWheel);
  }, []);

  const toView = (clientX: number, clientY: number) => {
    const rect = svgRef.current?.getBoundingClientRect();
    if (!rect) return { x: 0, y: 0 };
    return {
      x: (clientX - rect.left) * (WIDTH / rect.width),
      y: (clientY - rect.top) * (HEIGHT / rect.height),
    };
  };

  const onPointerDown = (event: React.PointerEvent<SVGSVGElement>) => {
    if (event.button !== 0 || (event.target as Element).closest(".map-node")) return;
    event.currentTarget.setPointerCapture(event.pointerId);
    dragStart.current = { clientX: event.clientX, clientY: event.clientY, view };
    setDragging(true);
  };

  const onPointerMove = (event: React.PointerEvent<SVGSVGElement>) => {
    if (!dragStart.current) return;
    const delta = toView(event.clientX, event.clientY);
    const start = toView(dragStart.current.clientX, dragStart.current.clientY);
    const dx = delta.x - start.x;
    const dy = delta.y - start.y;
    setView(panBy(dragStart.current.view, dx, dy));
  };

  const onPointerUp = (event: React.PointerEvent<SVGSVGElement>) => {
    if (!dragStart.current) return;
    event.currentTarget.releasePointerCapture(event.pointerId);
    dragStart.current = null;
    setDragging(false);
  };

  const onSvgKeyDown = (event: React.KeyboardEvent<SVGSVGElement>) => {
    switch (event.key) {
      case "+":
      case "=":
        event.preventDefault();
        setView((current) => zoomAt(current, 1.25, WIDTH / 2, HEIGHT / 2));
        break;
      case "-":
      case "_":
        event.preventDefault();
        setView((current) => zoomAt(current, 0.8, WIDTH / 2, HEIGHT / 2));
        break;
      case "0":
      case "Home":
      case "r":
      case "R":
        event.preventDefault();
        setView(IDENTITY_VIEW);
        break;
      case "ArrowLeft":
        event.preventDefault();
        setView((current) => panBy(current, -PAN_STEP, 0));
        break;
      case "ArrowRight":
        event.preventDefault();
        setView((current) => panBy(current, PAN_STEP, 0));
        break;
      case "ArrowUp":
        event.preventDefault();
        setView((current) => panBy(current, 0, -PAN_STEP));
        break;
      case "ArrowDown":
        event.preventDefault();
        setView((current) => panBy(current, 0, PAN_STEP));
        break;
    }
  };

  return <>
    <div className="graph-controls">
      <button className="button" aria-label={t("Zoom out")} onClick={() => zoom(0.8)}>−</button>
      <button className="button" aria-label={t("Zoom in")} onClick={() => zoom(1.25)}>+</button>
      <button className="button" onClick={() => setView(IDENTITY_VIEW)}>{t("Fit")}</button>
      <small>{t("Drag to pan · ± to zoom")}</small>
    </div>
    <svg className={`graph-canvas${dragging ? " is-dragging" : ""}`} ref={svgRef}
      role="group" aria-label={t("Ecosystem map. Arrow keys pan, plus and minus zoom, 0 resets. Enter inspects a node.")}
      viewBox={`0 0 ${WIDTH} ${HEIGHT}`} tabIndex={0} onKeyDown={onSvgKeyDown}
      onPointerDown={onPointerDown} onPointerMove={onPointerMove} onPointerUp={onPointerUp} onPointerCancel={onPointerUp}>
      <g transform={`translate(${view.x} ${view.y}) scale(${view.k})`}>
        {edges.map(edge => {
          const a = nodeKey(edge.source), b = nodeKey(edge.target);
          const start = points.get(a)!, end = points.get(b)!;
          return <line key={`${a}/${b}/${edge.edge_type}`}
            x1={start.x} y1={start.y} x2={end.x} y2={end.y}
            className={a === selected || b === selected ? "incident" : ""}>
            <title>{graph.byKey.get(a)!.label} · {label(edge.edge_type.toLowerCase().replaceAll("_", " "))} · {graph.byKey.get(b)!.label}</title>
          </line>;
        })}
        {keys.map(key => {
          const node = graph.byKey.get(key)!;
          const { x, y } = points.get(key)!;
          const active = selected === key;
          const side = active ? 56 : keys.length > 30 ? 28 : 40;
          const label = node.label.split("/").pop()!;
          return (
            <g key={key} className={`map-node${active || connected?.has(key) ? "" : " muted-node"}`}
              transform={`translate(${x} ${y})`} role="button" tabIndex={0} aria-pressed={active}
              aria-label={`${t(kinds[node.node_type])} ${node.label}`}
              onClick={() => select(key)}
              onKeyDown={event => {
                if (event.key === "Enter" || event.key === " ") { event.preventDefault(); select(key); }
              }}>
              <title>{node.label}</title>
              {/* The paginated list also supplies full-size controls when zoomed out. */}
              {keys.length <= 13 && <circle className="hit-target" r="58" />}
              <rect className="tile" x={-side / 2} y={-side / 2} rx={node.node_type === "TOPIC" ? side / 2 : node.node_type === "DEVELOPER" ? 2 : 8}
                width={side} height={side} />
              <NodeIcon node={node} size={side - 4} centered />
              {(keys.length <= 13 || active) && <text x={active ? Math.min(WIDTH - 124, Math.max(124, x)) - x : 0}
                y={side / 2 + 20}>{truncateLabel(label, 15)}</text>}
            </g>
          );
        })}
      </g>
    </svg>
    <div className="map-key"><span className="repository">{t("Project")}</span><span className="topic">{t("Topic")}</span>
      {keys.some(key => graph.byKey.get(key)?.node_type === "DEVELOPER") && <span className="developer">{t("Developer")}</span>}
      <small>{t("Lines show recorded links")}</small>
    </div>
  </>;
}

export function EcoGraph({ graph, hub }: { graph: GraphIndex; hub?: Centrality }) {
  const { t } = useI18n();
  const [params, setParams] = useSearchParams();
  const location = useLocation();
  const navigate = useNavigate();
  const fallback = (hub && graph.byKey.get(nodeKey(hub))) ?? graph.byKey.values().next().value!;
  const requested = `${params.get("focusType")}:${params.get("focusId")}`;
  const found = graph.byKey.get(requested);
  const root = nodeKey(found ?? fallback);
  const depth = params.get("depth") === "2" ? 2 : 1;
  const filter = NODE_TYPES.find(type => type === params.get("type")) ?? "";
  const invalid = (!found && (params.has("focusType") || params.has("focusId"))) ||
    (params.has("depth") && params.get("depth") !== String(depth)) || (params.has("type") && !filter);
  const inspector = useRef<HTMLHeadingElement>(null);
  const lastRoot = useRef(root);
  useEffect(() => {
    if (lastRoot.current !== root) inspector.current?.focus();
    lastRoot.current = root;
  }, [root]);
  const [query, setQuery] = useState("");
  const [list, setList] = useState(false);
  const matches: GraphNode[] = [];
  if (query.trim()) {
    for (const node of graph.byKey.values()) {
      if (node.label.toLowerCase().includes(query.trim().toLowerCase())) matches.push(node);
      if (matches.length === 8) break;
    }
  }
  function focus(node: GraphNode) {
    setQuery("");
    if (nodeKey(node) === root) return;
    navigate(mapLink(node.node_type, node.node_id), { state: { previousFocus: root } });
  }
  function update(key: string, value: string) {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value); else next.delete(key);
    setParams(next, { replace: true, state: location.state });
  }
  return <section aria-label={t("Graph explorer")}>
    <div className="map-filters">
      <div className="node-search" onBlur={event => {
        if (!event.currentTarget.contains(event.relatedTarget)) setQuery("");
      }} onKeyDown={event => { if (event.key === "Escape") setQuery(""); }}>
        <input type="search" aria-label={t("Find a node")} placeholder={t("Find a node in the graph…")} value={query}
          onChange={event => setQuery(event.target.value)}
          onKeyDown={event => { if (event.key === "Enter" && matches[0]) focus(matches[0]); }} />
        {query.trim() && <div className="search-popup">
          <div className="search-note">{matches.length ? t("Focus on a result · Up to 8") : t("No matching nodes")}</div>
          {matches.map(node => <button key={nodeKey(node)} onClick={() => focus(node)}>
            <NodeIcon node={node} size={28} />{node.label} · {t(kinds[node.node_type])}</button>)}
        </div>}
      </div>
      <select aria-label={t("Depth")} value={depth} onChange={event => update("depth", event.target.value)}>
        <option value="1">{t("1 hop")}</option><option value="2">{t("2 hops")}</option>
      </select>
      <select aria-label={t("Neighbor type")} value={filter} onChange={event => update("type", event.target.value)}>
        <option value="">{t("All types")}</option>
        {NODE_TYPES.map(kind => <option value={kind} key={kind}>{t(pluralKinds[kind])}</option>)}
      </select>
      <button className="button" onClick={() => setList(!list)}>{list ? t("Show map") : t("Show list")}</button>
      <button className="button" onClick={() => { setParams({}, { replace: true }); setQuery(""); setList(false); }}>{t("Reset")}</button>
    </div>
    {invalid && <p className="notice" role="status">{t("Unknown focus or filter. Showing valid selections and catalog defaults.")}</p>}
    {location.state?.previousFocus && <button className="back-link" onClick={() => navigate(-1)}>{t("← Back to previous focus")}</button>}
    <Neighborhood inspector={inspector} key={`${root}/${depth}/${filter}/${location.key}`} {...{ graph, root, depth, filter, focus, list }}
      clear={() => update("type", "")} />
  </section>;
}

function Neighborhood({ graph, root, depth, filter, focus, list, clear, inspector }: {
  inspector: React.RefObject<HTMLHeadingElement>;
  graph: GraphIndex; root: string; depth: 1 | 2; filter: string;
  focus: (node: GraphNode) => void; list: boolean; clear: () => void;
}) {
  const { t, ru, label, word, plain } = useI18n();
  const [selected, setSelected] = useState(root);
  const [offset, setOffset] = useState(0);
  const [limit, setLimit] = useState(INITIAL_NEIGHBORS * depth);
  const nearby = useMemo(() => neighborhood(graph, root, depth, filter), [graph, root, depth, filter]);
  const projection = useMemo(() => projectNeighborhood(root, nearby, graph.edges, limit), [graph, root, nearby, limit]);
  const total = nearby.matches.length;
  const node = graph.byKey.get(selected)!;
  const via = nearby.parent.get(selected);
  const links = via ? graph.edges.filter(edge => (nodeKey(edge.source) === selected && nodeKey(edge.target) === via)
    || (nodeKey(edge.source) === via && nodeKey(edge.target) === selected)) : [];
  const pageSize = 8;
  const canExpand = total > projection.shown && projection.shown === limit && projection.keys.length < MAX_VISIBLE;
  const results = <div className="neighbors">
    <h3>{t("Neighbors of")} {graph.byKey.get(root)!.label}</h3>
    <small>{plain(total)} {word(total, "matches")} · {ru ? "Сначала по расстоянию, затем по имени" : "By distance, then name"}</small>
    {filter && <button className="back-link" onClick={clear}>{t("Clear filter")}</button>}
    <ul className="plain-list">
      {nearby.matches.slice(offset, offset + pageSize).map(key => {
        const match = graph.byKey.get(key)!;
        return <li key={key}><button onClick={() => setSelected(key)} aria-pressed={key === selected}>
          <NodeIcon node={match} size={28} />
          <span>{match.label}<small>{t(kinds[match.node_type])} · {nearby.parent.get(key) === root ? t("direct") : t("2 hops")}</small></span>
        </button></li>;
      })}
    </ul>
    {total > pageSize && <Pager offset={offset} total={total} limit={pageSize} onPage={setOffset} />}
  </div>;
  return <div className="map-layout">
    <div className="card map-stage">
      {list ? results : <>
        <Canvas {...{ graph, projection, selected }} select={setSelected} />
        <div className="map-caption">
          <span>{ru
            ? `Показано совпадений ${projection.shown} из ${plain(total)} · узлов ${projection.keys.length} · связей ${projection.edges.length} из ${plain(graph.edges.length)}`
            : `${projection.shown} of ${plain(total)} matches shown · ${projection.keys.length} nodes · ${projection.edges.length} of ${plain(graph.edges.length)} edges`}</span>
          {canExpand ? <button className="button" onClick={() => setLimit(limit + INITIAL_NEIGHBORS)}>{t("Show more")}</button> :
            total > projection.shown && <span>{t("Use the list for all matches.")}</span>}
          {projection.keys.length > projection.shown + 1 && <span>{t("Connecting nodes included for context.")}</span>}
        </div>
      </>}
    </div>
    <aside className="card inspector" aria-label={t("Node inspector")}>
      <div aria-live="polite">
        <div className="eyebrow">{t("Selected")} {t(kinds[node.node_type])}</div>
        <h2 tabIndex={-1} ref={inspector}><NodeIcon node={node} size={40} />{node.label}</h2>
        <p>{ru ? "Прямых соседей в графе " : ""}{plain(graph.adjacent.get(selected)?.size ?? 0)}{!ru && " direct neighbors in the tracked graph"}</p>
        {links.map(edge => <p key={edge.edge_type}>
          {graph.byKey.get(nodeKey(edge.source))!.label} · {label(edge.edge_type.toLowerCase().replaceAll("_", " "))} · {graph.byKey.get(nodeKey(edge.target))!.label}
        </p>)}
        {!list && !projection.keys.includes(selected) && <small>{t("Outside the visible subset.")}</small>}
      </div>
      <div className="actions">
        {selected !== root && <button className="button primary" onClick={() => focus(node)}>{t("Focus here")}</button>}
        <Link className={selected === root ? "button primary" : "button"} to={detail(node)}>{t("Open detail")}</Link>
        {node.node_type === "REPOSITORY" && <Link to={detail(node) + "#observations"}>{t("Evidence →")}</Link>}
      </div>
      {!list && results}
    </aside>
  </div>;
}
