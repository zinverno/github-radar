/** Deterministic 5×5 symmetric identicon-like tiles (own geometry/seeds; not GitHub avatars). */

const COLORS = [
  "#97b99b",
  "#b2a1cf",
  "#c69b81",
  "#7faac7",
  "#b2b981",
  "#c093a8",
  "#8cc3bb",
  "#a6b4cb",
] as const;

function hash(s: string): number {
  let h = 2166136261;
  for (let i = 0; i < s.length; i += 1) {
    h = Math.imul(h ^ s.charCodeAt(i), 16777619) >>> 0;
  }
  return h >>> 0;
}

function rng(seed: number): () => number {
  let n = seed >>> 0;
  return () => {
    n = (Math.imul(n, 1664525) + 1013904223) >>> 0;
    return n / 4294967296;
  };
}

export function identiconPattern(
  seed: string,
  x = 0,
  y = 0,
  side = 40,
  ambient = false,
): string {
  const r = rng(hash(seed));
  const color = COLORS[Math.floor(r() * COLORS.length)];
  const alpha = ambient ? 0.68 : 0.94;
  const cell = side * 0.15;
  const margin = side * 0.125;
  let tile = `<rect x="${x}" y="${y}" width="${side}" height="${side}" rx="${side * 0.09}" fill="${
    ambient ? "#293639" : "#283431"
  }" fill-opacity="${ambient ? 0.88 : 1}" stroke="${color}" stroke-opacity="${
    ambient ? 0.32 : 0.19
  }" stroke-width=".6"/>`;
  for (let j = 0; j < 5; j += 1) {
    for (let i = 0; i < 3; i += 1) {
      if (r() > 0.49) {
        const xs = i === 2 ? [2] : [i, 4 - i];
        for (const k of xs) {
          tile += `<rect x="${x + margin + k * cell}" y="${y + margin + j * cell}" width="${
            cell + 0.08
          }" height="${cell + 0.08}" fill="${color}" opacity="${alpha}"/>`;
        }
      }
    }
  }
  return tile;
}

export function identiconSvg(seed: string, side = 40): string {
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${side} ${side}" width="${side}" height="${side}">${identiconPattern(
    seed,
    0,
    0,
    side,
    false,
  )}</svg>`;
}

/** Repeating 560×480 tile for the signature field background. */
export function fieldTileUrl(variant: 1 | 2): string {
  const w = 560;
  const h = 480;
  const r = rng(hash(`field${variant}`));
  let out = "";
  for (let y = 0; y < 6; y += 1) {
    for (let x = 0; x < 7; x += 1) {
      if (r() < 0.18) continue;
      const size = 40 + Math.floor(r() * 19);
      const opacity = (0.4 + r() * 0.59).toFixed(2);
      const tx = x * 80 + 8 + Math.floor(r() * 12);
      const ty = y * 80 + 8 + Math.floor(r() * 12);
      out += `<g opacity="${opacity}" transform="translate(${tx} ${ty})">${identiconPattern(
        `radar-field-${variant}-${x}-${y}`,
        0,
        0,
        size,
        true,
      )}</g>`;
    }
  }
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}">${out}</svg>`;
  return `url("data:image/svg+xml,${encodeURIComponent(svg)}")`;
}

/** Local deterministic avatar fallback (not a GitHub profile image). */
export function localAvatarDataUri(seed: string, side = 40): string {
  return `data:image/svg+xml,${encodeURIComponent(identiconSvg(seed, side))}`;
}


/** Ambient tile groups as SVG inner markup (inline DOM — CSP-safe). */
export function fieldTileInner(variant: 1 | 2): string {
  const r = rng(hash(`field${variant}`));
  let out = "";
  for (let y = 0; y < 6; y += 1) {
    for (let x = 0; x < 7; x += 1) {
      if (r() < 0.18) continue;
      const size = 40 + Math.floor(r() * 19);
      const opacity = (0.4 + r() * 0.59).toFixed(2);
      const tx = x * 80 + 8 + Math.floor(r() * 12);
      const ty = y * 80 + 8 + Math.floor(r() * 12);
      out += `<g opacity="${opacity}" transform="translate(${tx} ${ty})">${identiconPattern(
        `radar-field-${variant}-${x}-${y}`,
        0,
        0,
        size,
        true,
      )}</g>`;
    }
  }
  return out;
}
