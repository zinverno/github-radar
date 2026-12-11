import { useEffect, useMemo, useRef } from "react";

import { identiconPathColor, identiconPathD } from "../lib/identicon";
import { useMotionState } from "./MotionContext";

const PITCH = 68;
const ICON = 56;
const CELLS = 8;
const PERIOD = CELLS * PITCH;

type PathCell = { col: number; row: number; d: string; fill: string };

function buildTileCells(): PathCell[] {
  const cells: PathCell[] = [];
  for (let row = 0; row < CELLS; row += 1) {
    for (let col = 0; col < CELLS; col += 1) {
      const seed = `sf-${col}-${row}`;
      const d = identiconPathD(seed, 0, 0, ICON);
      if (!d) continue;
      cells.push({ col, row, d, fill: identiconPathColor(seed) });
    }
  }
  return cells;
}

/**
 * Global identicon field: one 544×544 tile rasterized with Path2D and stamped
 * into a static oversized canvas; CSS translate3d moves the HTML surface.
 * No data-URI images (CSP), no per-frame JS.
 */
export function IdenticonField() {
  const { userPaused, systemReduced, paused, toggleUserPause } = useMotionState();
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const tile = useMemo(buildTileCells, []);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);

    const paint = () => {
      const surfaceW = window.innerWidth + PERIOD;
      const surfaceH = window.innerHeight + PERIOD;
      canvas.style.width = `${surfaceW}px`;
      canvas.style.height = `${surfaceH}px`;
      canvas.width = Math.ceil(surfaceW * dpr);
      canvas.height = Math.ceil(surfaceH * dpr);
      const ctx = canvas.getContext("2d");
      if (!ctx) return;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, surfaceW, surfaceH);

      // One period tile
      const tileCanvas = document.createElement("canvas");
      tileCanvas.width = PERIOD;
      tileCanvas.height = PERIOD;
      const tctx = tileCanvas.getContext("2d");
      if (!tctx) return;
      tctx.globalAlpha = 0.72;
      for (const cell of tile) {
        const path = new Path2D(cell.d);
        tctx.save();
        tctx.translate(cell.col * PITCH, cell.row * PITCH);
        tctx.fillStyle = cell.fill;
        tctx.fill(path);
        tctx.restore();
      }
      for (let y = 0; y < surfaceH; y += PERIOD) {
        for (let x = 0; x < surfaceW; x += PERIOD) {
          ctx.drawImage(tileCanvas, x, y);
        }
      }
    };

    paint();
    window.addEventListener("resize", paint);
    return () => window.removeEventListener("resize", paint);
  }, [tile]);

  return (
    <>
      <div className={`identicon-field${paused ? " is-paused" : ""}`} aria-hidden="true">
        <div className="identicon-field__surface">
          <canvas ref={canvasRef} className="identicon-field__canvas" />
        </div>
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
