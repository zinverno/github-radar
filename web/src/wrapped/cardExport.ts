type PosterDesign = {
  width: number;
  height: number;
  align: CanvasTextAlign;
  shapes: { d: string; scale: number; x: number; y: number; fill: string }[];
  words: { value: string; x: number; baseline: number; size: number; fill: string; weight: number; spacing?: number }[];
};

// Draw the same geometry directly. The read-only Web CSP disallows blob: images.
export async function png({ width, height, shapes, words, align }: PosterDesign) {
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext("2d")!;
  ctx.imageSmoothingEnabled = false;
  await document.fonts.ready;
  for (const s of shapes) {
    ctx.setTransform(s.scale, 0, 0, s.scale, s.x, s.y);
    ctx.fillStyle = s.fill;
    ctx.fill(new Path2D(s.d));
  }
  ctx.resetTransform();
  ctx.textAlign = align;
  for (const t of words) {
    ctx.font = `${t.weight} ${t.size}px Geist, sans-serif`;
    ctx.fillStyle = t.fill;
    ctx.letterSpacing = (t.spacing ?? 0) + "px";
    ctx.fillText(t.value, t.x, t.baseline);
  }
  return new Promise<Blob>((resolve, reject) =>
    canvas.toBlob((b) => (b ? resolve(b) : reject()), "image/png"),
  );
}

export async function vector(svg: SVGSVGElement) {
  const copy = svg.cloneNode(true) as SVGSVGElement;
  copy.removeAttribute("class");
  copy.querySelectorAll("[class]").forEach((el) => el.removeAttribute("class"));
  const [latin, cyrillic, license] = await Promise.all([
    import("../brand/geist-latin.woff2?inline"),
    import("../brand/geist-cyrillic.woff2?inline"),
    import("../brand/Geist-OFL.txt?raw"),
  ]);
  const rules = document.createElementNS(svg.namespaceURI, "style");
  rules.textContent = `@font-face{font-family:Geist;src:url(${latin.default});font-weight:100 900}
    @font-face{font-family:Geist;src:url(${cyrillic.default});font-weight:100 900;unicode-range:U+0400-045F,U+0490-0491,U+04B0-04B1,U+2116}`;
  const metadata = document.createElementNS(svg.namespaceURI, "metadata");
  metadata.textContent = license.default;
  copy.prepend(metadata, rules);
  return new Blob([new XMLSerializer().serializeToString(copy)], { type: "image/svg+xml;charset=utf-8" });
}
