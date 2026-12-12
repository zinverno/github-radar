/** Deterministic 5×5 symmetric identicon-like tiles (own geometry/seeds; not GitHub avatars). */

export const COLORS = [
  "#97b99b",
  "#b2a1cf",
  "#c69b81",
  "#7faac7",
  "#b2b981",
  "#c093a8",
  "#8cc3bb",
  "#a6b4cb",
] as const;

export function hash(s: string): number {
  let h = 2166136261;
  for (let i = 0; i < s.length; i += 1) {
    h = Math.imul(h ^ s.charCodeAt(i), 16777619) >>> 0;
  }
  return h >>> 0;
}

export function rng(seed: number): () => number {
  let n = seed >>> 0;
  return () => {
    n = (Math.imul(n, 1664525) + 1013904223) >>> 0;
    return n / 4294967296;
  };
}

export type TileRect = {
  x: number;
  y: number;
  w: number;
  h: number;
  rx?: number;
  fill: string;
  fillOpacity?: number;
  stroke?: string;
  strokeOpacity?: number;
  strokeWidth?: number;
  opacity?: number;
};

/** Flat rect list for one identicon tile (pure data — safe in .ts). */
export function identiconRects(
  seed: string,
  x = 0,
  y = 0,
  side = 40,
  ambient = false,
): TileRect[] {
  const r = rng(hash(seed));
  const color = COLORS[Math.floor(r() * COLORS.length)] ?? COLORS[0];
  const alpha = ambient ? 0.68 : 0.94;
  const cell = side * 0.15;
  const margin = side * 0.125;
  const out: TileRect[] = ambient
    ? []
    : [
        {
          x,
          y,
          w: side,
          h: side,
          rx: side * 0.09,
          fill: "#283431",
          fillOpacity: 1,
          stroke: color,
          strokeOpacity: 0.19,
          strokeWidth: 0.6,
        },
      ];
  for (let j = 0; j < 5; j += 1) {
    for (let i = 0; i < 3; i += 1) {
      if (r() > 0.49) {
        const xs = i === 2 ? [2] : [i, 4 - i];
        for (const cx of xs) {
          out.push({
            x: x + margin + cx * cell,
            y: y + margin + j * cell,
            w: cell + 0.08,
            h: cell + 0.08,
            fill: color,
            opacity: alpha,
          });
        }
      }
    }
  }
  return out;
}

/** Ambient tile groups for one 560×480 field tile (pure data). */
export function fieldTileRects(variant: 1 | 2): Array<{ tx: number; ty: number; opacity: number; rects: TileRect[] }> {
  const r = rng(hash(`field${variant}`));
  const groups: Array<{ tx: number; ty: number; opacity: number; rects: TileRect[] }> = [];
  for (let y = 0; y < 6; y += 1) {
    for (let x = 0; x < 7; x += 1) {
      if (r() < 0.1) continue;
      const size = 40 + Math.floor(r() * 19);
      const opacity = Number((0.55 + r() * 0.45).toFixed(2));
      const tx = x * 80 + 8 + Math.floor(r() * 12);
      const ty = y * 80 + 8 + Math.floor(r() * 12);
      groups.push({
        tx,
        ty,
        opacity,
        rects: identiconRects(`radar-field-${variant}-${x}-${y}`, 0, 0, size, true),
      });
    }
  }
  return groups;
}


/** Single SVG path for ambient identicon cells (cheaper than many <rect>). */
export function identiconPathD(seed: string, x = 0, y = 0, side = 56): string {
  const r = rng(hash(seed));
  const cell = side * 0.15;
  const margin = side * 0.125;
  let d = "";
  for (let j = 0; j < 5; j += 1) {
    for (let i = 0; i < 3; i += 1) {
      if (r() > 0.49) {
        const xs = i === 2 ? [2] : [i, 4 - i];
        for (const cx of xs) {
          const px = x + margin + cx * cell;
          const py = y + margin + j * cell;
          const w = cell + 0.08;
          d += `M${px} ${py}h${w}v${w}h${-w}z`;
        }
      }
    }
  }
  return d;
}

export function identiconPathColor(seed: string): string {
  const r = rng(hash(seed));
  return COLORS[Math.floor(r() * COLORS.length)] ?? COLORS[0];
}
