import { identicon } from "../lib/identicon";
import type { GraphNode } from "../lib/types";

type Props = {
  kind: GraphNode["node_type"];
  id: number | string;
  size?: number;
  centered?: boolean;
};

// Project IDs, topic names and developer logins are shared with the search API.
export function Identicon({ kind, id, size = 32, centered = false }: Props) {
  const { color, path } = identicon(`${kind}:${String(id).toLowerCase()}`);
  const offset = centered ? -size / 2 : 0;
  const radius = kind === "TOPIC" ? 15 : kind === "DEVELOPER" ? 2 : 6;
  return (
    <svg className="identicon-tile" aria-hidden="true" x={offset} y={offset}
      viewBox="0 0 30 30" width={size} height={size} fill={color}>
      <rect width="30" height="30" rx={radius} fill="#171c20" />
      <rect width="30" height="30" rx={radius} opacity=".14" />
      <path d={path} transform="translate(5 5) scale(4)" shapeRendering="crispEdges" />
    </svg>
  );
}
