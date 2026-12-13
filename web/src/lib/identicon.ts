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

/** Single SVG path for ambient identicon cells (cheaper than many <rect>). */
export function identiconPathD(seed: string, x = 0, y = 0, side = 56): string {
  const r = rng(hash(seed));
  const cell = side / 6;
  const margin = side * 0.1;
  let d = "";
  for (let j = 0; j < 5; j += 1) {
    for (let i = 0; i < 3; i += 1) {
      if (r() > 0.49) {
        const xs = i === 2 ? [2] : [i, 4 - i];
        for (const cx of xs) {
          const px = x + margin + cx * cell;
          const py = y + margin + j * cell;
          const w = cell * 0.81;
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
