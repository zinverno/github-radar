import { useRef, useState, type ReactNode } from "react";
import masks from "../../brand/masks.json";
import { maskPath } from "../../lib/identicon";
import art from "../art.json";
import { png, vector } from "../cardExport";
import { loadEdition, type Edition, type EditionAccess } from "./edition";

const sizes = [[1200, 630], [1080, 1080], [1080, 1920]] as const;
const lime = "#c3fb62", milk = "#faf9ef", grey = "#b7c1bc";

function design(ru: boolean, format: number, all: Edition["groups"]["all"]) {
  const [width, height] = sizes[format]!;
  const wide = format === 0, tall = format === 2;
  const x = wide ? 58 : 64;
  const y = tall ? 1555 : wide ? 483 : 726;
  const second = wide ? 341 : 514;
  const number = (v: number) => v.toLocaleString(ru ? "ru" : "en");
  const percent = (v: number) => (v * 100 / all.decided).toFixed(2).replace(".", ru ? "," : ".") + "%";
  const text = (x: number, baseline: number, value: string, size: number, fill = milk, weight = 550, em = -.016) =>
    ({ x, baseline, value, size, fill, weight, spacing: size * em });
  const words = [
    text(x + 49, 81, "GitHub Radar", 31, milk, 680),
    text(width - (wide ? 287 : 298), 79, ru ? "16 ДЕКАБРЯ 2026" : "16 DECEMBER 2026", 21, grey, 580, .04),
    text(x, tall ? 321 : wide ? 222 : 248, "Wrapped", tall ? 182 : wide ? 112 : 102, milk, 700, -.04),
    text(x - 4, tall ? 542 : wide ? 366 : 397, "2026", tall ? 230 : wide ? 152 : 156, lime, 790, -.05),
    text(x, y - (wide ? 24 : 115), number(all.total) + (ru ? " проекта" : " projects"), wide ? 39 : 73, milk, 660),
    text(x, y + (wide ? 63 : 53), percent(all.primary), wide ? 41 : 74, "#c2a4ff", 700),
    text(second, y + (wide ? 63 : 53), percent(all.extra), wide ? 41 : 74, "#79e7d4", 700),
    text(x, y + (wide ? 96 : 101), ru ? "ИИ в основе" : "AI at the core", wide ? 21 : 32, milk, 500),
    text(second, y + (wide ? 96 : 101), ru ? "ИИ как функция" : "AI as a feature", wide ? 21 : 32, milk, 500),
    text(wide ? 686 : x, y + (wide ? 62 : 189), ru
      ? `Среди ${number(all.decided)} оценённых проектов`
      : `Out of ${number(all.decided)} classified projects`, wide ? 22 : 30, grey),
    text(wide ? 686 : x, y + (wide ? 96 : 242), "radar.zinverno.workers.dev", wide ? 22 : 30, grey),
  ];
  const [left, top, zoom] = tall ? [137, 589, 1.18] : wide ? [699, 85, .633] : [552, 126, .68];
  const part = (d: string, x: number, y: number, scale: number, fill: string) =>
    ({ d, x: left + x * zoom, y: top + y * zoom, scale: scale * zoom, fill });
  const shapes = [
    { d: `M0 0H${width}V${height}H0Z`, x: 0, y: 0, scale: 1, fill: "#101316" },
    { d: maskPath(masks["logo-signal"]), x, y: 53, scale: 6.6, fill: lime },
    { d: `M${x} 0H${width - x}v2H${x}Z`, x: 0, y: y + (wide ? 2 : -49), scale: 1, fill: "#424c49" },
    ...art.layers.map(l => part(art.shape, l.x, l.y, 30, l.color)),
    part(art.face, 65, 250, 30, "#0d1010"),
    ...art.sparks.map(s => part(art.spark, s.x, s.y, s.size, s.color)),
  ];
  return { width, height, align: "left" as const, shapes, words };
}

type Props = EditionAccess & {
  ru: boolean; option: number; setOption: (i: number) => void; report: boolean;
  how: ReactNode; again: ReactNode; catalog: ReactNode; quiz: ReactNode;
};

export function Poster({ ru, facts, onUnavailable, option, setOption, report, how, again, catalog, quiz }: Props) {
  const svg = useRef<SVGSVGElement>(null);
  const [failed, setFailed] = useState(false);
  const format = option === 3 ? 0 : option;
  const image = design(ru, format, facts.groups.all);
  const { width, height } = image;
  async function save(ext: "png" | "svg") {
    setFailed(false);
    try {
      const file = ext === "png" ? await png(image) : await vector(svg.current!);
      // The report may have been withdrawn while the card was open.
      if (!await loadEdition().catch(() => null)) return onUnavailable();
      const a = document.createElement("a");
      a.href = URL.createObjectURL(file);
      a.download = `Radar-Wrapped-2026-${ru ? "ru" : "en"}-${width}x${height}.${ext}`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 10000);
    } catch {
      setFailed(true);
    }
  }
  return <>
    {!report && option === 3 ? how : <div className="yr-copy">
      <div className="w26-label"><span aria-hidden="true"/>{ru ? "Итоги года" : "Year in review"}</div>
      <h2>{ru ? "Забери итоги с собой" : "Take it with you"}</h2>
      {quiz}
      <p>{ru ? "Выбери формат карточки для поста или истории." : "Choose a card size for a post or story."}</p>
      <div className="w26-options" role="group" aria-label={ru ? "Формат" : "Format"}>
        {sizes.map(([w, h], i) => <button key={i} aria-pressed={i === format}
          onClick={() => setOption(i)}>{w} × {h}</button>)}
      </div>
      <div className="w26-actions">
        <button className="w26-primary" onClick={() => void save("png")}>PNG ↓</button>
        <button className="w26-text" onClick={() => void save("svg")}>SVG ↓</button>
        {!report && <button className="w26-text" onClick={() => setOption(3)}>{ru ? "Как считали" : "Method"} ↗</button>}
      </div>
      {failed && <small role="alert">{ru ? "Не удалось сохранить карточку. Обнови страницу." : "Could not save this card. Reload the page."}</small>}
      <div className="w26-actions">{again}{catalog}</div>
      <small className="yr-note"><a href="/wrapped/2026/personal">{ru ? "Личные итоги по 12 декабря" : "Personal results through December 12"} ↗</a></small>
    </div>}
    <div className="yr-vis">
      <div className="yr-poster">
        <svg ref={svg} key={format} width={width} height={height} viewBox={`0 0 ${width} ${height}`}
          role="img" aria-label={image.words.map(t => t.value).join(" · ")} fontFamily="Geist,sans-serif">
          {image.shapes.map((s, i) => <path key={i} d={s.d} shapeRendering="crispEdges" fill={s.fill}
            transform={`translate(${s.x} ${s.y}) scale(${s.scale})`}/>)}
          {image.words.map((t, i) => <text key={i} x={t.x} y={t.baseline} fill={t.fill}
            fontSize={t.size} fontWeight={t.weight} letterSpacing={t.spacing}>{t.value}</text>)}
        </svg>
      </div>
      {report && <div className="yr-method">{how}</div>}
    </div>
  </>;
}
