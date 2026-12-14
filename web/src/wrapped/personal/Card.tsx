import { useRef, useState } from "react";
import { inks, layers } from "./icons";
import { names } from "./metrics";
import { confidenceLabels, type Facts, type Reading } from "./snapshots";
import art from "../art.json";

const paper = "#0d1010",
  white = "#faf9ef";
const spark = "M2 0H3V2H5V3H3V5H2V3H0V2H2Z";

type CardProps = { facts: Facts; profile: Reading; values: [string, number][]; ru: boolean };
function design({ facts, profile, values, ru }: CardProps, tall: boolean) {
  const { kind } = facts;
  const username = (profile.synthetic ? "" : "@") + profile.login;
  const label = kind ? names[kind] : ru ? "Мой год" : "My year";
  const certainty = confidenceLabels[facts.confidence][ru ? 0 : 1];
  const edition = !kind
    ? ru
      ? "Наблюдаемая активность"
      : "Observed activity"
    : facts.confidence === "high"
      ? certainty
      : (ru ? "Предварительно" : "Tentative") + "  ·  " + certainty;
  const caption = profile.synthetic
    ? ru
      ? "СИНТЕТИЧЕСКИЙ ПРИМЕР"
      : "SYNTHETIC EXAMPLE"
    : "GITHUB  /  " + profile.fetchedAt.slice(0, 10);
  const height = tall ? 1920 : 1080;
  const first = new Date(Date.UTC(2026, 0, 1 + (facts.offset ?? 0))).toISOString();
  const period =
    facts.offset === null
      ? ru
        ? "По 12.12.2026 UTC"
        : "Through 12.12.2026 UTC"
      : first.slice(8, 10) + "." + first.slice(5, 7) + " – 12.12.2026 UTC";
  const [ink, mid, far] = kind ? inks[kind] : (["#e6e9dc", "#afb7b4", "#737971"] as const);
  const unit = tall ? 48 : 22;
  const y = tall ? 360 : 130;
  const figure = kind
    ? layers(kind).map((s) => ({ ...s, scale: unit, x: 540 + unit * (s.x - 8.5), y: y + unit * s.y }))
    : [
        { d: art.shape, scale: unit, x: 540 - 6.5 * unit, y: y + 2 * unit, fill: mid },
        { d: art.face, scale: unit, x: 540 - 6.5 * unit, y: y + 2 * unit, fill: paper },
      ];
  const shapes = [
    { d: `M0 0H1080V${height}H0Z`, x: 0, y: 0, scale: 1, fill: paper },
    ...figure,
    { d: spark, scale: 14, x: 92, y: y + unit * 2, fill: mid },
    { d: spark, scale: 9, x: tall ? 954 : 903, y: y + unit * 12, fill: ink },
    { d: spark, scale: 7, x: 820, y: tall ? 242 : y - 12, fill: white },
    { d: spark, scale: 8, x: tall ? 106 : 184, y: y + unit * 12, fill: far },
    { d: "M0 0H120V4H0Z M208 0H328V4H208Z", x: 376, y: tall ? 108 : 68, scale: 1, fill: "#313734" },
    ...[far, mid, ink].map((fill, i) => ({
      d: "M0 0H16V16H0Z",
      x: 508 + i * 24,
      y: tall ? 102 : 62,
      scale: 1,
      fill,
    })),
    { d: "M0 0H928V3H0Z", x: 76, y: height - 194, scale: 1, fill: "#313734" },
  ];
  const text = (value: string, x: number, baseline: number, size: number, fill = white, weight = 650) => ({
    value,
    x,
    baseline,
    size,
    fill,
    weight,
  });
  const words = [
    text("GITHUB RADAR", 170, tall ? 119 : 80, 29),
    text("WRAPPED  /  2026", 875, tall ? 119 : 80, 29, ink),
    text(username, 540, tall ? 1215 : 531, Math.min(60, Math.floor(950 / (username.length + 1))), white, 550),
    text(
      label,
      540,
      tall ? 1370 : 650,
      !kind ? 116 : kind === "specialist" || kind === "connector" ? 133 : 140,
      ink,
      770,
    ),
    ...(facts.secondary
      ? [text("+ " + names[facts.secondary], 540, tall ? 1433 : 697, tall ? 50 : 36, mid)]
      : []),
    text(
      edition,
      540,
      facts.secondary ? (tall ? 1496 : 736) : tall ? 1456 : 709,
      tall ? 34 : 26,
      "#cdd3ce",
      530,
    ),
    text(period, 540, height - 128, 32, white, 550),
    text(caption, 540, height - 62, 26, ink),
  ];
  values.forEach(([label, n], i) => {
    const x = 540 + 330 * (i - (values.length - 1) / 2);
    const value = n.toLocaleString(ru ? "ru" : "en");
    words.push(
      text(value, x, height - 266, Math.min(68, Math.floor(440 / value.length)), white, 720),
      text(label, x, height - 226, 25, "#cdd3ce", 500),
    );
  });
  return { height, shapes, words, label, figure };
}

type Artwork = ReturnType<typeof design>;

// Draw the same geometry directly. The read-only Web CSP disallows blob: images.
async function png({ height, shapes, words }: Artwork) {
  const canvas = document.createElement("canvas");
  canvas.width = 1080;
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
  ctx.textAlign = "center";
  for (const t of words) {
    ctx.font = `${t.weight} ${t.size}px Geist, sans-serif`;
    ctx.fillStyle = t.fill;
    ctx.fillText(t.value, t.x, t.baseline);
  }
  return new Promise<Blob>((resolve, reject) =>
    canvas.toBlob((b) => (b ? resolve(b) : reject()), "image/png"),
  );
}

async function vector(svg: SVGSVGElement) {
  const copy = svg.cloneNode(true) as SVGSVGElement;
  copy.removeAttribute("class");
  copy.querySelectorAll("[class]").forEach((el) => el.removeAttribute("class"));
  const [latin, cyrillic, license] = await Promise.all([
    import("../../brand/geist-latin.woff2?inline"),
    import("../../brand/geist-cyrillic.woff2?inline"),
    import("../../brand/Geist-OFL.txt?raw"),
  ]);
  const rules = document.createElementNS(svg.namespaceURI, "style");
  rules.textContent = `@font-face{font-family:Geist;src:url(${latin.default});font-weight:100 900}
    @font-face{font-family:Geist;src:url(${cyrillic.default});font-weight:100 900;unicode-range:U+0400-045F,U+0490-0491,U+04B0-04B1,U+2116}`;
  const metadata = document.createElementNS(svg.namespaceURI, "metadata");
  metadata.textContent = license.default;
  copy.prepend(metadata, rules);
  return new Blob([new XMLSerializer().serializeToString(copy)], { type: "image/svg+xml;charset=utf-8" });
}

export function Card(props: CardProps) {
  const { facts, profile, ru } = props;
  const [tall, setTall] = useState(false);
  const [failed, setFailed] = useState(false);
  const poster = useRef<SVGSVGElement>(null);
  const image = design(props, tall);
  const draw = (s: Artwork["shapes"][number], i: number) => (
    <path
      key={i}
      className={s.d === spark ? "wp-spark" : undefined}
      shapeRendering="crispEdges"
      fill={s.fill}
      transform={`translate(${s.x} ${s.y}) scale(${s.scale})`}
      d={s.d}
    />
  );
  async function save(format: "png" | "svg") {
    setFailed(false);
    try {
      const file = format === "png" ? await png(image) : await vector(poster.current!);
      const a = document.createElement("a");
      a.download = `radar-2026-${profile.synthetic ? "demo-" + (facts.kind ?? "year") : profile.login}-${ru ? "ru" : "en"}-1080x${image.height}.${format}`;
      a.href = URL.createObjectURL(file);
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 10000);
    } catch {
      setFailed(true);
    }
  }
  return (
    <div
      className="wp-card"
      style={{ "--accent": facts.kind ? inks[facts.kind][0] : "var(--text)" } as React.CSSProperties}
    >
      <svg
        ref={poster}
        className="wp-poster"
        viewBox={`0 0 1080 ${image.height}`}
        width="1080"
        height={image.height}
        role="img"
        aria-label={
          (profile.synthetic
            ? ru
              ? "Синтетическая карточка "
              : "Synthetic card "
            : "@" + profile.login + " · ") + image.label
        }
        aria-description={image.words.map((t) => t.value).join(" · ")}
        fontFamily="Geist,sans-serif"
        textAnchor="middle"
      >
        {draw(image.shapes[0]!, 0)}
        <g className="wp-glyph">{image.figure.map(draw)}</g>
        {image.shapes.slice(1 + image.figure.length).map(draw)}
        {image.words.map((t, i) => (
          <text key={i} fill={t.fill} x={t.x} y={t.baseline} fontSize={t.size} fontWeight={t.weight}>
            {t.value}
          </text>
        ))}
      </svg>
      <div className="w26-options" role="group" aria-label={ru ? "Экспорт карточки" : "Card export"}>
        <div className="wp-ratio" role="group" aria-label={ru ? "Пропорции" : "Aspect ratio"}>
          <button aria-pressed={!tall} onClick={() => setTall(false)}>
            1:1
          </button>
          <button aria-pressed={tall} onClick={() => setTall(true)}>
            9:16
          </button>
        </div>
        <button className="wp-download" onClick={() => void save("png")}>
          PNG ↓
        </button>
        <button onClick={() => void save("svg")}>SVG ↓</button>
      </div>
      {failed && <small role="alert">{ru ? "Ошибка сохранения" : "Could not export"}</small>}
    </div>
  );
}
