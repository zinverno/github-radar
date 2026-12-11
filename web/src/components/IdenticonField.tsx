import { useMemo } from "react";

import { fieldTileRects, type TileRect } from "../lib/identicon";
import { IdenticonRects } from "./Identicon";
import { useMotionState } from "./MotionContext";

type Props = {
  variant?: "hero" | "ambient";
};

const TILE_W = 560;
const TILE_H = 480;

function FieldTile({ groups }: { groups: Array<{ tx: number; ty: number; opacity: number; rects: TileRect[] }> }) {
  return (
    <>
      {groups.map((g, i) => (
        <g key={i} opacity={g.opacity} transform={`translate(${g.tx} ${g.ty})`}>
          <IdenticonRects rects={g.rects} />
        </g>
      ))}
    </>
  );
}

/**
 * Decorative identicon field. Inline SVG (CSP-safe). 3×3 periodic geometry so
 * CSS translate of one tile period never exposes empty regions.
 */
export function IdenticonField({ variant = "ambient" }: Props) {
  const { userPaused, systemReduced, paused, toggleUserPause } = useMotionState();
  const tile1 = useMemo(() => fieldTileRects(1), []);
  const tile2 = useMemo(() => fieldTileRects(2), []);

  const layer = (groups: typeof tile1, alt = false) => (
    <g className={`identicon-field__layer${alt ? " identicon-field__layer--alt" : ""}`}>
      {[-1, 0, 1].map((row) =>
        [-1, 0, 1].map((col) => (
          <g key={`${row}:${col}`} transform={`translate(${col * TILE_W} ${row * TILE_H})`}>
            <FieldTile groups={groups} />
          </g>
        )),
      )}
    </g>
  );

  return (
    <>
      <div
        className={`identicon-field identicon-field--${variant}${paused ? " is-paused" : ""}`}
        aria-hidden="true"
      >
        <svg
          className="identicon-field__svg"
          viewBox={`0 0 ${TILE_W} ${TILE_H}`}
          preserveAspectRatio="xMidYMid slice"
          focusable="false"
        >
          {layer(tile1)}
          {layer(tile2, true)}
        </svg>
      </div>
      {variant === "hero" ? (
        <div className="identicon-field__motion">
          <button
            type="button"
            className="motion-toggle"
            aria-pressed={!userPaused}
            aria-label={
              systemReduced
                ? "Background animation disabled by reduced motion preference"
                : userPaused
                  ? "Resume background animation"
                  : "Pause background animation"
            }
            disabled={systemReduced}
            onClick={toggleUserPause}
          >
            {systemReduced ? "Reduced motion" : userPaused ? "Motion off" : "Motion on"}
          </button>
        </div>
      ) : null}
    </>
  );
}
