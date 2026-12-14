import { useState, type CSSProperties } from "react";
import { identicon } from "../lib/identicon";
import art from "./art.json";

const masks = Array.from({ length: 128 }, (_, i) => identicon("wrapped-2026:" + i).path);
const stagger = [2, 5, 0, 3, 1, 4, 2, 0, 4, 1];

function grid() {
  const bar = document.querySelector(".w26-head")?.getBoundingClientRect().height ?? 0;
  const height = innerHeight - 2 * bar;
  const pitch = Math.max(64, innerWidth / 11, height / stagger.length);
  const columns = Math.max(1, Math.round(innerWidth / pitch));
  const rows = stagger.slice(0, Math.max(1, Math.round(height / pitch)));
  return { columns, rows, last: rows.indexOf(Math.max(...rows)) };
}

type Props = { from: number; to: number; revealing: boolean; onPhaseEnd: () => void };

export function Mosaic({ from, to, revealing, onPhaseEnd }: Props) {
  const [{ columns, rows, last }] = useState(grid);
  const seed = Math.min(from, to);
  const back = from > to;
  return <div aria-hidden="true" className={"w26-mosaic" + (revealing ? " w26-uncover" : "")}
    style={{ "--edge": back ? "-100%" : "100%", gridTemplateRows: `repeat(${rows.length}, 1fr)` } as CSSProperties}>
    {rows.map((delay, y) => <div key={y}
      style={{ "--lag": delay * 16 + "ms", gridTemplateColumns: `repeat(${columns}, 1fr)` } as CSSProperties}
      onAnimationEnd={y === last ? e => {
        // Only the last moving row can advance the story, never a morphing glyph.
        if (e.target === e.currentTarget) onPhaseEnd();
      } : undefined}>
      {Array.from({ length: columns }, (_, x) => {
        const col = back ? columns - 1 - x : x;
        const i = seed * 17 + y * columns + col;
        const { color } = art.layers[(col + y + seed) % art.layers.length]!;
        const dark = (col * 3 + y * 2 + seed) % 7 < 3;
        const morph = (col * 2 + y + seed) % 3 === 0;
        return <svg key={x} viewBox="-1 -1 7 7" shapeRendering="crispEdges"
          style={{ "--tile": color, background: dark ? "var(--paper)" : "var(--mosaic-ink)",
            fill: dark ? "var(--mosaic-ink)" : "var(--paper)" } as CSSProperties}>
          <path d={masks[i % masks.length]} />
          {morph && <path d={masks[(i + 53) % masks.length]} opacity="0" />}
        </svg>;
      })}
    </div>)}
  </div>;
}
