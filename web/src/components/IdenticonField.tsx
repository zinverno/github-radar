import { useMemo } from "react";

import { identiconRects, type TileRect } from "../lib/identicon";
import { IdenticonRects } from "./Identicon";
import { useMotionState } from "./MotionContext";

/** CSS-pixel grid: one identicon every 68px (56px tile + 12px gap). */
const PITCH = 68;
const ICON = 56;
/** Super-tile side in cells; 3×3 copies make translate(-period,+period) seamless. */
const CELLS = 8;
const PERIOD = CELLS * PITCH; // 544

function cellRects(col: number, row: number): TileRect[] {
  return identiconRects(
    `sf-${((col % CELLS) + CELLS) % CELLS}-${((row % CELLS) + CELLS) % CELLS}`,
    0,
    0,
    ICON,
    true,
  );
}

/**
 * Single global identicon field behind the whole UI.
 * No viewBox scaling (1 SVG unit = 1 CSS px). One drift direction.
 */
export function IdenticonField() {
  const { userPaused, systemReduced, paused, toggleUserPause } = useMotionState();

  const tiles = useMemo(() => {
    const out: Array<{ key: string; tx: number; ty: number; rects: TileRect[] }> = [];
    // 3×3 super-tiles so a single period shift never shows a gap.
    for (let blockY = -1; blockY <= 1; blockY += 1) {
      for (let blockX = -1; blockX <= 1; blockX += 1) {
        for (let row = 0; row < CELLS; row += 1) {
          for (let col = 0; col < CELLS; col += 1) {
            out.push({
              key: `${blockX}:${blockY}:${col}:${row}`,
              tx: blockX * PERIOD + col * PITCH,
              ty: blockY * PERIOD + row * PITCH,
              rects: cellRects(col, row),
            });
          }
        }
      }
    }
    return out;
  }, []);

  return (
    <>
      <div className={`identicon-field${paused ? " is-paused" : ""}`} aria-hidden="true">
        <svg className="identicon-field__svg" width="100%" height="100%" focusable="false">
          <g className="identicon-field__layer">
            {tiles.map((t) => (
              <g key={t.key} transform={`translate(${t.tx} ${t.ty})`}>
                <IdenticonRects rects={t.rects} />
              </g>
            ))}
          </g>
        </svg>
      </div>
      <div className="motion-dock">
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
    </>
  );
}
