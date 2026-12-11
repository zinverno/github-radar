import { useMemo } from "react";

import { identiconRects, type TileRect } from "../lib/identicon";
import { IdenticonRects } from "./Identicon";
import { useMotionState } from "./MotionContext";

/** 56px identicon on a 68px pitch → 8×8 cells = 544px pattern period. */
const PITCH = 68;
const ICON = 56;
const CELLS = 8;
const PERIOD = CELLS * PITCH;

function cellRects(col: number, row: number): TileRect[] {
  return identiconRects(`sf-${col}-${row}`, 0, 0, ICON, true);
}

/**
 * One global identicon field (CSP-safe inline SVG).
 * A single 544×544 userSpaceOnUse pattern fills an oversized rect;
 * the surface is shifted by exactly one period so the cycle is seamless.
 */
export function IdenticonField() {
  const { userPaused, systemReduced, paused, toggleUserPause } = useMotionState();

  const patternCells = useMemo(() => {
    const out: Array<{ key: string; tx: number; ty: number; rects: TileRect[] }> = [];
    for (let row = 0; row < CELLS; row += 1) {
      for (let col = 0; col < CELLS; col += 1) {
        out.push({
          key: `${col}:${row}`,
          tx: col * PITCH,
          ty: row * PITCH,
          rects: cellRects(col, row),
        });
      }
    }
    return out;
  }, []);

  return (
    <>
      <div className={`identicon-field${paused ? " is-paused" : ""}`} aria-hidden="true">
        <svg
          className="identicon-field__svg"
          width="100%"
          height="100%"
          focusable="false"
          data-period={PERIOD}
        >
          <defs>
            <pattern
              id="identicon-field-pattern"
              patternUnits="userSpaceOnUse"
              width={PERIOD}
              height={PERIOD}
            >
              {patternCells.map((cell) => (
                <g key={cell.key} transform={`translate(${cell.tx} ${cell.ty})`}>
                  <IdenticonRects rects={cell.rects} />
                </g>
              ))}
            </pattern>
          </defs>
          <g className="identicon-field__layer">
            {/* Oversized surface: covers viewport + PERIOD in all directions. */}
            <rect
              x={0}
              y={-PERIOD}
              width="300%"
              height="300%"
              fill="url(#identicon-field-pattern)"
            />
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
