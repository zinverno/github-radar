import { layers } from "./icons";
import type { Kind } from "./metrics";

export function Mascot({ kind }: { kind: Kind }) {
  return (
    <svg viewBox="0 0 17 15" className="wp-character" aria-hidden="true" shapeRendering="crispEdges">
      {layers(kind).map(({ d, fill, x, y }) => (
        <path key={fill} fill={fill} transform={`translate(${x} ${y})`} d={d} />
      ))}
    </svg>
  );
}
