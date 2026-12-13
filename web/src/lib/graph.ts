import type { GraphEdge, GraphNode } from "./types";

export type NodeKey = string;

export const NODE_TYPES: GraphNode["node_type"][] = ["DEVELOPER", "REPOSITORY", "TOPIC"];

/** Bounded per-type node budget for the visualization projection. */
export const MAX_PER_ROW = 18;

/** Cap on direct neighbours pulled into the focused projection. */
export const MAX_NEIGHBORS = 30;

export function nodeKey(node: { node_type: string; node_id: number }): NodeKey {
  return `${node.node_type}:${node.node_id}`;
}

export function scoreOf(node: GraphNode): number {
  return node.weighted_degree;
}

export function byScoreDesc(a: GraphNode, b: GraphNode): number {
  if (b.weighted_degree !== a.weighted_degree) return b.weighted_degree - a.weighted_degree;
  if (b.degree !== a.degree) return b.degree - a.degree;
  return a.label.localeCompare(b.label);
}

export function indexGraph(nodes: GraphNode[], edges: GraphEdge[]) {
  const byKey = new Map<NodeKey, GraphNode>();
  for (const node of nodes) byKey.set(nodeKey(node), node);

  const adjacent = new Map<NodeKey, Set<NodeKey>>();
  for (const edge of edges) {
    const source = nodeKey(edge.source);
    const target = nodeKey(edge.target);
    if (!byKey.has(source) || !byKey.has(target) || source === target) continue;
    const a = adjacent.get(source);
    if (a) a.add(target);
    else adjacent.set(source, new Set([target]));
    const b = adjacent.get(target);
    if (b) b.add(source);
    else adjacent.set(target, new Set([source]));
  }

  return { byKey, adjacent, edges };
}

export type GraphIndex = ReturnType<typeof indexGraph>;

// Only display is bounded. An unfiltered list still visits every reachable node.
export const MAX_VISIBLE = MAX_PER_ROW * NODE_TYPES.length;
export const INITIAL_NEIGHBORS = 12;

export function neighborhood(graph: GraphIndex, root: NodeKey, depth: 1 | 2, filter: string) {
  const parent = new Map<NodeKey, NodeKey>();
  const matches: NodeKey[] = [];
  let layer = [root];
  for (let hop = 0; hop < depth; hop++) {
    const next = [];
    for (const from of layer) {
      for (const key of graph.adjacent.get(from) ?? []) {
        if (key === root || parent.has(key)) continue;
        parent.set(key, from);
        next.push(key);
      }
    }
    next.sort((a, b) => {
      const first = graph.byKey.get(a)!;
      const second = graph.byKey.get(b)!;
      return first.label.localeCompare(second.label, "en") || a.localeCompare(b, "en");
    });
    for (const key of next) {
      if (!filter || graph.byKey.get(key)!.node_type === filter) matches.push(key);
    }
    layer = next;
  }
  return { matches, parent };
}

export function projectNeighborhood(
  root: NodeKey,
  nearby: ReturnType<typeof neighborhood>,
  edges: GraphEdge[],
  limit: number,
) {
  const visible = new Set([root]);
  let shown = 0;
  for (const key of nearby.matches) {
    const via = nearby.parent.get(key)!;
    if (shown >= limit || visible.size + (visible.has(via) ? 1 : 2) > MAX_VISIBLE) break;
    // A type filter never detaches a two-hop result from its real intermediate node.
    visible.add(via);
    visible.add(key);
    shown++;
  }
  return {
    keys: [...visible],
    shown,
    edges: edges.filter(e => visible.has(nodeKey(e.source)) && visible.has(nodeKey(e.target))),
  };
}

export interface GraphProjection {
  nodes: GraphNode[];
  edges: GraphEdge[];
  byKey: Map<NodeKey, GraphNode>;
  visibleEdgeCount: number;
  totalEdgeCount: number;
  counts: Record<GraphNode["node_type"], { total: number; shown: number }>;
  truncated: boolean;
  selectedKey: NodeKey | null;
  neighborKeys: Set<NodeKey>;
  /** Full undirected adjacency over all supplied edges. */
  adjacentKeys: Map<NodeKey, Set<NodeKey>>;
}

/**
 * Deterministic, bounded projection of the full graph for rendering.
 *
 * Rows are capped per type; the focused selection (and its neighbourhood)
 * wins the budget, then the most-connected remaining nodes fill the rest, all
 * ordered by the API's existing centrality scores (weighted degree, degree,
 * label).  Edges are kept only when both endpoints are visible.
 */
export function projectGraph(
  nodes: GraphNode[],
  edges: GraphEdge[],
  selectedKey: NodeKey | null,
  maxPerRow: number = MAX_PER_ROW,
): GraphProjection {
  const { byKey, adjacent } = indexGraph(nodes, edges);
  const rankedByType: Record<GraphNode["node_type"], GraphNode[]> = {
    DEVELOPER: [],
    REPOSITORY: [],
    TOPIC: [],
  };
  for (const node of nodes) rankedByType[node.node_type].push(node);
  for (const type of NODE_TYPES) rankedByType[type].sort(byScoreDesc);

  const active = selectedKey !== null && byKey.has(selectedKey) ? selectedKey : null;
  let neighborKeys = new Set<NodeKey>();
  if (active !== null) {
    const neighbours = adjacent.get(active) ?? new Set<NodeKey>();
    neighborKeys = new Set([...neighbours].slice(0, MAX_NEIGHBORS));
  }

  const chosen = new Set<NodeKey>();
  for (const type of NODE_TYPES) {
    const ranked = rankedByType[type];
    for (const node of ranked) {
      if (chosen.size >= maxPerRow * 3) break;
      const key = nodeKey(node);
      const isActive = key === active;
      const isNeighbour = neighborKeys.has(key);
      if (!chosen.has(key) && (isActive || isNeighbour)) chosen.add(key);
    }
  }
  for (const type of NODE_TYPES) {
    const ranked = rankedByType[type];
    let taken = 0;
    for (const node of ranked) {
      if (taken >= maxPerRow) break;
      const key = nodeKey(node);
      if (chosen.has(key)) {
        taken += 1;
        continue;
      }
      if (chosen.size >= maxPerRow * 3) break;
      chosen.add(key);
      taken += 1;
    }
  }

  const visible: GraphNode[] = [];
  const order = new Map<NodeKey, number>();
  for (const node of nodes) {
    if (chosen.has(nodeKey(node))) {
      order.set(nodeKey(node), visible.length);
      visible.push(node);
    }
  }

  const visibleEdges: GraphEdge[] = [];
  for (const edge of edges) {
    if (chosen.has(nodeKey(edge.source)) && chosen.has(nodeKey(edge.target))) {
      visibleEdges.push(edge);
    }
  }

  const counts = { DEVELOPER: { total: 0, shown: 0 }, REPOSITORY: { total: 0, shown: 0 }, TOPIC: { total: 0, shown: 0 } };
  for (const node of nodes) counts[node.node_type].total += 1;
  for (const node of visible) counts[node.node_type].shown += 1;
  const truncated = NODE_TYPES.some((type) => counts[type].shown < counts[type].total);

  return {
    nodes: visible,
    edges: visibleEdges,
    byKey,
    visibleEdgeCount: visibleEdges.length,
    totalEdgeCount: edges.length,
    counts,
    truncated,
    selectedKey: active,
    neighborKeys,
    adjacentKeys: adjacent,
  };
}

/** Long labels are clipped for rendering; a tooltip carries the full text. */
export function truncateLabel(label: string, maxLength = 16): string {
  const safe = Math.max(3, maxLength);
  return label.length > safe ? `${label.slice(0, safe - 1)}…` : label;
}