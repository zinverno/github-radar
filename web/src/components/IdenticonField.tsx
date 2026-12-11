import { useMemo } from "react";

import { fieldTileInner } from "../lib/identicon";
import { useMotionState } from "./MotionContext";

type Props = {
  variant?: "hero" | "ambient";
};

const TILE_W = 560;
const TILE_H = 480;

/**
 * Decorative identicon field (own 5×5 symmetric seeds — not GitHub avatars).
 * Inline SVG (CSP default-src 'self'). Geometry is 2×2 periodic so the CSS
 * translate cycle of exactly one tile is seamless. Shared motion via MotionProvider.
 */
export function IdenticonField({ variant = "ambient" }: Props) {
  const { userPaused, systemReduced, paused, toggleUserPause } = useMotionState();
  const inner1 = useMemo(() => fieldTileInner(1), []);
  const inner2 = useMemo(() => fieldTileInner(2), []);

  // 2×2 repetition: translate(-TILE_W, TILE_H) maps the drawing onto itself.
  const tile = (inner: string) => (
    <>
      <g dangerouslySetInnerHTML={{ __html: inner }} />
      <g transform={`translate(${TILE_W},0)`} dangerouslySetInnerHTML={{ __html: inner }} />
      <g transform={`translate(0,${TILE_H})`} dangerouslySetInnerHTML={{ __html: inner }} />
      <g transform={`translate(${TILE_W},${TILE_H})`} dangerouslySetInnerHTML={{ __html: inner }} />
    </>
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
        >
          <g className="identicon-field__layer">{tile(inner1)}</g>
          <g className="identicon-field__layer identicon-field__layer--alt">{tile(inner2)}</g>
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
