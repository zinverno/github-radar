/** Horizontal runs on a shared 5 × 5 integer grid. Only unlit cells are empty. */
export function maskPath(rows: readonly string[]): string {
  let d = "";
  for (const [y, row] of rows.entries()) {
    for (const run of row.matchAll(/1+/g)) {
      d += `M${run.index} ${y}h${run[0].length}v1H${run.index}z`;
    }
  }
  return d;
}

const palette = [
  "#91c5eb", "#eba78d", "#a4cfa1", "#c5a6ed",
  "#e4c078", "#80d1c5", "#e79fb9", "#a6b0ef",
] as const;

/** Keep the original mirrored patterns and derive a separate swatch from the seed. */
export function identicon(seed: string) {
  let hash = 2166136261;
  for (let i = 0; i < seed.length; i++) {
    hash = Math.imul(hash ^ seed.charCodeAt(i), 16777619) >>> 0;
  }
  const color = palette[(hash >>> 24) % palette.length]!;
  const rows = Array.from({ length: 5 }, () => {
    const bits = Array.from({ length: 3 }, () => {
      hash = (Math.imul(hash, 1664525) + 1013904223) >>> 0;
      return hash / 4294967296 > 0.49 ? "1" : "0";
    });
    return bits.join("") + bits[1] + bits[0];
  });
  const count = rows.join("").replaceAll("0", "").length;
  // Keep even very sparse or solid seeds legible at 16 px.
  if (count < 6 || count > 19) rows[2] = count < 6 ? "11011" : "00100";
  return { color, path: maskPath(rows) };
}
