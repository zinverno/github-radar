import { useMemo } from "react";

import { identiconRects, type TileRect } from "../lib/identicon";

function Rects({ rects }: { rects: TileRect[] }) {
  return (
    <>
      {rects.map((r, i) => (
        <rect
          key={i}
          x={r.x}
          y={r.y}
          width={r.w}
          height={r.h}
          rx={r.rx}
          fill={r.fill}
          fillOpacity={r.fillOpacity}
          stroke={r.stroke}
          strokeOpacity={r.strokeOpacity}
          strokeWidth={r.strokeWidth}
          opacity={r.opacity}
        />
      ))}
    </>
  );
}

/** Local deterministic identicon tile (not a GitHub profile image). */
export function Identicon({ seed, size = 32 }: { seed: string; size?: number }) {
  const rects = useMemo(() => identiconRects(seed, 0, 0, size, false), [seed, size]);
  return (
    <svg
      className="identicon-tile"
      viewBox={`0 0 ${size} ${size}`}
      width={size}
      height={size}
      aria-hidden="true"
      focusable="false"
    >
      <Rects rects={rects} />
    </svg>
  );
}

export function IdenticonRects({ rects }: { rects: TileRect[] }) {
  return <Rects rects={rects} />;
}
