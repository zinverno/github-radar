import { NumberRoll } from "./NumberRoll";
import { useRanks } from "./motion";
import { useState } from "react";
import { Link } from "react-router-dom";
import { personalEntry } from "./paths";
import { Depth } from "./Depth";
import examples from "./examples.json";
import comparison from "./comparison.json";
import { identicon } from "../lib/identicon";
import type { Selection } from "./IndexList";
import art from "./art.json";
import study from "./study.json";
import checks from "./checks.json";
import { ArchiveNote, PopularityCheck, PushHistory } from "./Research";

type Props = { filtered: boolean; toggle: React.ReactNode; index: number; ru: boolean; report?: boolean; go: (i: number) => void; inspect: (s: Selection) => void };
const full = study.depths[3]!;
const cutoff = study.receipt.B.to_utc.slice(0, 19).replace("T", " ") + " UTC";
const figures = import.meta.glob<string>("./exports/*", { query: "?inline", import: "default" });
const formats = ["1080x1920", "1080x1080", "1200x630"];
// Keep the original paths at rest. The last subpath is the mouth.
const mouth = art.face.lastIndexOf("M");

export function Signal() {
  return <svg viewBox="0 0 680 620" className="w26-art" shapeRendering="crispEdges" aria-hidden="true">
    <g className="w26-cat">
      {art.layers.map(({ x, y, color }) => <path key={color} fill={color} transform={`translate(${x} ${y}) scale(30)`} d={art.shape} />)}
      <g transform="translate(65 250) scale(30)" fill="#0d1010">
        <path className="w26-eyes" d={art.face.slice(0, mouth)} />
        <path d={art.face.slice(mouth)} />
      </g>
    </g>
    {art.sparks.map(({ x, y, color, size }) => <path key={x} className="w26-spark" d={art.spark} fill={color} transform={`translate(${x} ${y}) scale(${size})`} />)}
  </svg>;
}

function Avatar({ repo }: { repo: {local: number; id: number} }) {
  const icon = identicon(repo.local ? "REPOSITORY:" + repo.local : "github:" + repo.id);
  return <svg viewBox="0 0 5 5" shapeRendering="crispEdges" aria-hidden="true"><path fill={icon.color} d={icon.path}/></svg>;
}

function Share({ ru }: {ru: boolean}) {
  const [size, setSize] = useState(formats[2]!);
  const [failed, setFailed] = useState(false);
  async function save(ext: string) {
    setFailed(false);
    try {
      const file = `wrapped-2026-${ru ? "ru" : "en"}-${size}.${ext}`;
      const a = document.createElement("a");
      a.href = await figures["./exports/" + file]!();
      a.download = file;
      a.click();
    } catch { setFailed(true); }
  }
  return <>
    <div>
      <h2>{ru ? "Год в одной карточке" : "One year in a frame"}</h2>
      <p>{ru ? "Карточки показывают все 2 027 проектов выборки А без фильтра и время среза." :
        "Each card covers all 2,027 projects in sample A without filters and includes the snapshot time."}</p>
      <div className="w26-options">{formats.map((f, i) => <button key={f} onClick={() => setSize(f)}
        aria-pressed={size === f}>{["9:16", "1:1", "40:21"][i]}</button>)}</div>
      <small>{size.replace("x", " × ")} px · {ru ? "Русский" : "English"}</small>
      <div className="w26-actions"><button className="w26-primary" onClick={() => void save("png")}>PNG ↓</button>
        <button className="w26-text" onClick={() => void save("svg")}>SVG ↓</button></div>
      {failed && <p role="alert">{ru ? "Не удалось загрузить файл. Повторите попытку." : "Download failed. Please try again."}</p>}
    </div>
    <div className="w26-preview">
      <div key={size} className={"w26-poster card-" + formats.indexOf(size)}>
        <b>GitHub Radar</b><strong>Wrapped <em>2026</em></strong><Signal />
        <small>{full.n.toLocaleString(ru ? "ru" : "en")} {ru ? "проектов" : "projects"} · {full.total.toLocaleString(ru ? "ru" : "en")} ★ · {full.osi} OSI</small>
        <span>{ru ? "Публичные без форков" : "Public non-forks"} · 01.01–12.12.2026<br/>{cutoff}</span>
      </div>
    </div>
  </>;
}

export function Chapters({ index, ru, go, inspect, filtered, toggle, report = false }: Props) {
  const [option, setOption] = useState(0);
  const [detail, setDetail] = useState(0);
  const view = filtered ? comparison.filtered : comparison.all;

  const num = (n: number) => n.toLocaleString(ru ? "ru" : "en");
  const dec = (n: number, precision = 1) => n.toLocaleString(ru ? "ru" : "en", {maximumFractionDigits: precision});
  const pct = (n: number) => dec(n * 100) + "%";
  const tag = (text: string) => <div className="w26-label"><span aria-hidden="true"/> {text}</div>;
  const inspectButton = (text: string, selection: Selection = {}) =>
    <button className="w26-text" onClick={() => inspect(selection)}>{text} <span>↗</span></button>;
  const tabs = (names: string[]) => <div className="w26-options">
    {names.map((s, i) => <button key={s} onClick={() => { setOption(i); setDetail(0); setSelected(""); }} aria-pressed={option === i}>{s}</button>)}
  </div>;
  const [selected, setSelected] = useState("");
  const bars = option ? view.licenses : view.languages;
  const ranks = useRanks(bars, ru);
  const highlight = (select: () => void) => ({
    onPointerEnter: select, onFocus: select, onClick: select,
  });
  switch (index) {
    case 0:
      return <>
        <div className="w26-intro">
          <div className="w26-coverline">{tag(ru ? "Год на GitHub" : "A year on GitHub")}
            <button className="w26-text" onClick={() => go(9)}>{ru ? "Как считали" : "Method"} ↗</button></div>
          <h1>Wrapped <em>2026</em></h1>
          <p>{ru ? <>Что заметили на GitHub? <strong>{num(full.n)} проектов</strong> по числу звёзд среди новых публичных репозиториев.</> :
            <>What caught developers’ attention? <strong>{num(full.n)} projects</strong> ranked by stars among new public repositories.</>}</p>
          <small>{ru ? "Созданы 1 янв. — 12 дек." : "Created Jan 1 – Dec 12"} · {ru ? "Срез" : "Snapshot"} {cutoff}</small>
          <div className="w26-actions"><button className="w26-primary" onClick={() => go(1)}>{ru ? "Смотреть итоги" : "Start the story"} <span>→</span></button>
            <Link className="w26-personal" to={personalEntry} aria-label={ru ? "Получить мои итоги" : "Get my Wrapped"}>
              <span>{ru ? "Получить мои итоги" : "Get my Wrapped"}</span><span>{ru ? "Мои итоги" : "My Wrapped"}</span>
            </Link></div>
        </div>
        <Signal />
      </>;
    case 1: {
      const first = view.groups[0]!;
      return <>
        <div>
          {tag(ru ? "Выборка А · Рейтинг R10" : "Sample A · R10 ranking")}
          <h2>{ru ? "Первая десятка" : "The leading ten"}</h2>
          <NumberRoll value={first.stars / view.total * 100} ru={ru} decimals={1} suffix="%"/>
          <p>{ru ? `${num(first.stars)} из ${num(view.total)} звёзд выборки приходятся на ${first.n} проектов с исходных мест 1–10.` :
            `${num(first.stars)} of ${num(view.total)} stars in the sample belong to ${first.n} projects from the original ranks 1–10.`}</p>
          {toggle}
          {inspectButton(ru ? "Все проекты" : "Browse all projects")}
          <small className="w26-leader-note">{ru
            ? "У семи лидеров есть явные метки ИИ. У проектов на местах 2, 5 и 7 тегов нет вообще. По README все три тоже связаны с ИИ. Описания взяты из README, классификация R10 сохранена."
            : "Seven leaders have explicit AI tags. Ranks 2, 5 and 7 have no tags at all, yet all three READMEs describe AI projects. The summaries follow the READMEs. R10 classifications are unchanged."}</small>
        </div>
        <ol className="w26-rows">{view.leaders.map((repo, i) =>
          <li key={repo.id} style={{animationDelay:i*44+"ms"}}><a href={"https://github.com/" + repo.name} target="_blank" rel="noreferrer">
            <small>{String(repo.rank).padStart(2, "0")}</small><Avatar repo={repo}/>
            <strong>{repo.name}<small>{checks.leaders[repo.rank - 1]![ru ? 0 : 1]}</small></strong>
            <b>{num(repo.stars)} ★<small>{pct(repo.stars/view.total)}</small></b>
          </a></li>)}</ol>
      </>;
    }
    case 2: return <Depth {...{ru, filtered, toggle, inspect, report}}/>;
    case 3: {
      const current = bars.find(item => item.name === selected) ?? bars[0]!;
      const label = (name:string) => ru && name === "Unknown" ? "Не указан" : name;
      return <>
        <div>
          {tag(ru ? "Выборка А · Языки и лицензии" : "Sample A · Languages & licenses")}
          <h2>{option ? (ru ? "Открытый код?" : "Open source?") : (ru ? "На чём пишут" : "What we write in")}</h2>
          {tabs(ru ? ["Языки", "Лицензии"] : ["Languages", "Licenses"])}
          <NumberRoll value={current.n} ru={ru} />
          <h3>{label(current.name)} · {pct(current.n/view.n)}</h3>
          <p>{option ? <>{ru ? "Лицензия из списка OSI" : "OSI-listed license"} · <strong>{pct(view.osi / view.n)}</strong>
            {" "}({num(view.osi)} / {num(view.n)}). {ru ? "Сверили SPDX из GitHub. Открытый доступ сам по себе не гарантирует такую лицензию." :
            "Checked against GitHub’s SPDX field. Public visibility alone isn’t enough."}</> :
            (ru ? `Основной язык по данным GitHub. У ${num(view.missing)} из ${num(view.n)} проектов язык не указан.` :
              `Primary language reported by GitHub. ${num(view.missing)} of ${num(view.n)} projects have no language recorded.`)}</p>
          {toggle}
          {filtered && <small>{ru ? "В списке остаются ИИ-проекты без явных меток. Меняется состав выборки, вывод о росте популярности языка сделать нельзя." :
            "AI projects without explicit tags can remain. The filter changes the sample and cannot establish a rise in language popularity."}</small>}
          {inspectButton(option ? (ru ? "Проекты с лицензией OSI" : "OSI matches") : (ru ? "Найти проект" : "Find a project"), {osi: !!option})}
        </div>
        <div><small>{ru ? "Первые шесть по числу проектов" : "Top six by project count"} · n = {num(view.n)}</small>
          <div className="w26-bars" ref={ranks}>
            {bars.map(({name,n},i) => <button key={name} data-row={name} aria-pressed={name===current.name}
              {...highlight(() => setSelected(name))}>
              <strong>{label(name)}</strong><b>{num(n)}</b>
              <span><i style={{transform: `scaleX(${n/bars[0]!.n})`, animationDelay:i*45+"ms"}} /></span>
            </button>)}
          </div>
          <small>{ru ? "Длина полосы относительно лидера" : "Bars relative to the leader"} · {num(bars[0]!.n)}</small>
          {!!option && <small>{ru ? "NOASSERTION — GitHub не распознал лицензию. Совпадение SPDX не заменяет проверку кода." : "NOASSERTION means GitHub could not identify the license. SPDX matches are a metadata check."}</small>}
        </div>
      </>;
    }
    case 4: {
      const pair = view.pairs[option]!;
      const only = ru ? "Только " : "Only ";
      const segments = [
        [pair.a, only + pair.a, pair.na - pair.joint],
        ["∩", ru ? "Обе метки" : "Both tags", pair.joint],
        [pair.b, only + pair.b, pair.nb - pair.joint],
      ] as const;
      const segment = detail || 2;
      return <>
        <div>
          {tag(ru ? "Выборка А · Исходные теги" : "Sample A · Original tags")}
          <h2>{ru ? "Встречаются вместе" : "Seen together"}</h2>
          <NumberRoll value={pair.lift} ru={ru} decimals={2} suffix="×"/>
          <p>{pair.lift === null ? (ru ? "У одной из меток нет проектов в этой выборке. Lift не определён." : "One tag is absent from the sample. Lift is undefined.") : ru ? `В ${num(pair.joint)} проектах есть оба тега. При независимом распределении по ${num(view.n)} проектам ожидали бы ${dec(pair.na * pair.nb / view.n)}. Совпадение тегов не доказывает интеграцию.` :
            `${num(pair.joint)} projects carry both tags. Under independence across ${num(view.n)} projects we’d expect ${dec(pair.na * pair.nb / view.n)}. Shared tags do not establish integration.`}</p>
          {toggle}
          {pair.joint > 0 && inspectButton(ru ? "Посмотреть пересечение" : "See shared projects", { pair: [pair.a, pair.b] })}
        </div>
        <div>
          <div className="w26-venn" key={pair.a + filtered}>
            {segments.map(([name, text, n], i) => <button key={name} aria-pressed={i+1===segment}
              aria-label={text + " · " + n} {...highlight(() => setDetail(i+1))}>
              {name}<b>{n}</b>
            </button>)}
          </div>
          <strong>{segments[segment-1]![1]} · {segments[segment-1]![2]} / {num(view.n)}</strong>
          <small>{pair.a} · {pair.na} &nbsp; {pair.b} · {pair.nb}</small>
          <small>{ru ? "Lift = общие × N / (слева × справа). Схема без масштаба." : "Lift = shared × N / (left × right). Not to scale."}</small>
          <div className="w26-pair-list">{view.pairs.map((p, i) => <button key={p.a} onClick={() => {setOption(i); setDetail(0);}}
            aria-pressed={i === option}>{p.a} + {p.b}<b>{p.joint}</b></button>)}</div>
        </div>
      </>;
    }
    case 5: {
      const values = option ? study.watch.map(x => x.oss) : view.created;
      const labels = ru ? ["Янв","Фев","Мар","Апр","Май","Июн","Июл","Авг","Сен","Окт","Ноя","Дек"] :
        ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
      const i = detail || (option ? 11 : 3);
      return <>
        <div>
          {tag(option ? (ru ? "Публичные архивы" : "Public archives") : (ru ? "Выборка А · Календарь" : "Sample A · Calendar"))}
          <h2>{option ? (ru ? "Два источника расходятся" : "Two sources disagree") : (ru ? "Когда начинали" : "When they started")}</h2>
          {tabs(ru ? ["Создание", "События GitHub"] : ["Created", "GitHub events"])}
          <NumberRoll value={option ? values[i-1]! / study.watch[i-1]!.ch : values[i-1]!} ru={ru} decimals={1} suffix={option ? "×" : ""}/>
          <p>{option ? (ru ? "Число записей WatchEvent в OSSInsight делим на число записей в ClickHouse за тот же месяц." :
            "WatchEvent rows in OSSInsight divided by rows in ClickHouse for the same month.") :
            (ru ? "Проекты из списка по месяцу создания. У ранних проектов было больше времени набрать звёзды. Декабрь учтён по 12-е включительно." :
              "Ranked projects by creation month. Early projects had more time to earn stars. December only includes the first 12 days.")}</p>
          {!option && toggle}
          {!option && inspectButton(ru ? "Проекты месяца" : "See this month", {month: "2026-" + String(i).padStart(2, "0")})}
          {(option || report) && <div className="w26-archive">
            <ArchiveNote ru={ru} />
            <small>{ru ? "В архивах есть пропуски с 24 мая 2025 года. 31 августа 2026 года OSSInsight изменил сбор данных. Даже совпадение чисел до этой даты не гарантирует полноту." :
              "The archives have gaps from May 24, 2025. OSSInsight changed collection on August 31, 2026. Even matching counts before that date cannot establish completeness."}</small>
          </div>}
        </div>
        <div>
          <h3>{labels[i - 1]} 2026 · {option ? "WatchEvent" : num(values[i-1]!)}</h3>
          <div className="w26-months">{values.map((n, j) =>
            <button key={j} aria-pressed={i === j+1} {...highlight(() => setDetail(j + 1))}
              aria-label={labels[j] + " " + num(n) + (option ? " / " + num(study.watch[j]!.ch) : "")}>
              <span><i style={{transform: `scaleY(${n / Math.max(...values)})`, animationDelay:j*40+"ms"}}/>
                {!!option && <i style={{transform: `scaleY(${study.watch[j]!.ch / Math.max(...values)})`, animationDelay:j*40+"ms"}}/>}</span>
              {labels[j]}</button>)}</div>
          {option ? <div className="w26-series"><span>OSSInsight · {num(values[i-1]!)}</span><span>ClickHouse · {num(study.watch[i-1]!.ch)}</span></div> :
            <small>{ru ? "Выберите месяц на графике" : "Select a month on the chart"} · n = {num(view.n)}</small>}
          {report && <PushHistory ru={ru} />}
        </div>
      </>;
    }
    case 6: {
      const group = view.groups[option === 0 ? 1 : option === 1 ? 0 : 7]!;
      const top = view.groups[1]!, tail = view.groups[7]!;
      const position = Math.min(detail || Math.floor(view.curve.length / 2)+1,view.curve.length)-1;
      const point = view.curve[position]!;
      const legend = ru ? `${pct(point.x)} проектов · ${pct(point.y)} звёзд` : `${pct(point.x)} of projects · ${pct(point.y)} of stars`;
      return <>
        <div>
          {tag(ru ? "Выборка А · Концентрация внимания" : "Sample A · Attention concentration")}
          <h2>{ru ? "Звёзды делятся не поровну" : "An uneven sky"}</h2>
          {tabs(["Top 100","Top 10","1001–2027"])}
          <NumberRoll value={group.stars / view.total * 100} ru={ru} decimals={1} suffix="%"/>
          <p>{ru ? `${num(group.n)} из ${num(view.n)} проектов (${pct(group.n/view.n)}) собрали ${num(group.stars)} из ${num(view.total)} звёзд. Медиана по выборке — ${num(view.median)} ★.` :
            `${num(group.n)} of ${num(view.n)} projects (${pct(group.n/view.n)}) account for ${num(group.stars)} of ${num(view.total)} stars. The sample median is ${num(view.median)} ★.`}</p>
          {toggle}
          {inspectButton(ru ? "Открыть группу" : "See group", {start:group.start,depth:group.end})}
          <small>{ru ?
            `Места 1–100 против 1001–2027. У первых ${num(top.n)} проектов в ${dec(top.stars / tail.stars, 2)} раза больше звёзд, чем у последних ${num(tail.n)} вместе (${num(top.stars)} против ${num(tail.stars)}).` :
            `Ranks 1–100 vs. 1001–2027. The first ${num(top.n)} hold ${dec(top.stars / tail.stars, 2)}× as many stars as the last ${num(tail.n)} combined (${num(top.stars)} vs. ${num(tail.stars)}).`}</small>
        </div>
        <figure>
          <h3>{ru ? "Кривая Лоренца" : "Lorenz curve"}</h3>
          <svg className="w26-curve" viewBox="0 0 500 320" role="img" aria-label={ru ? "Накопленная доля звёзд по доле проектов, от меньших к большим" : "Cumulative star share by project share, smallest first"}>
            {[0, 25, 50, 75, 100].map(n => <g key={n}>
              <path d={`M54 ${274 - n*2.5}h424`} stroke="#3b424d"/>
              <text x="43" y={279 - n*2.5} textAnchor="end">{n}%</text>
              <text x={54 + n*4.24} y="301" textAnchor="middle">{n}%</text>
            </g>)}
            <path d="M54 274L478 24" stroke="currentColor" strokeDasharray="6 6" />
            <polyline key={String(filtered)} pathLength="1" strokeDasharray="1" fill="none" stroke="var(--accent)" strokeWidth="5" points={view.curve.map(v => [54 + 424*v.x,274 - 250*v.y].join(",")).join(" ")}/>
            <circle cx={54 + 424*point.x} cy={274 - 250*point.y} r="7" stroke="var(--paper)" strokeWidth="2" fill="var(--accent)"/>
          </svg>
          <div className="w26-reader">
            <input type="range" min="0" max={view.curve.length-1} value={position} onChange={e=>setDetail(e.target.valueAsNumber+1)}
              aria-label={ru?"Точка кривой Лоренца":"Lorenz curve point"} aria-valuetext={legend}/>
            <output>{legend}</output>
          </div>
          <figcaption>{ru ? "Слева направо — проекты от меньшего к большему. По вертикали — накопленная доля звёзд. Пунктир — равенство." :
            "Projects ordered from fewest stars to most, with cumulative stars on the vertical axis. The dashed line marks equality."}</figcaption>
          <b>Gini {dec(view.gini,3)} · HHI {dec(view.hhi,6)}</b>
          <small>{ru ? " · Джини измеряет неравенство, HHI — сумму квадратов долей звёзд всех проектов." :
            " · Gini measures inequality. HHI sums squared star shares across the full sample."}</small>
        </figure>
      </>;
    }
    case 7: {
      const list = option ? study.picks : examples;
      const pick = list[detail]!;
      return <>
        <div>
          {tag(option ? (ru ? "Выборка Б · Каталог R09" : "Sample B · R09 catalog") :
            (ru ? "Выборка А · Рейтинг R10" : "Sample A · R10 ranking"))}
          <h2>{ru ? "Что взять в работу" : "Worth a closer look"}</h2>
          {tabs(ru ? ["Рейтинг R10","Каталог R09"] : ["R10 ranking","R09 catalog"])}
          <p>{option ? (ru ? "Девять проектов из разнообразного каталога репозиториев разных лет. Звёзды зафиксированы в R09." :
              "Nine picks from a diverse catalog spanning multiple years. Star counts were recorded in R09.") :
            (ru ? "Четыре примера из 2 027 проектов. Ссылка ведёт на конкретную версию файла. Здесь показан исходный рейтинг без фильтра." :
              "Four picks from all 2,027 projects, with links to specific file revisions. Original unfiltered ranks.")}</p>
          <div className="w26-picks">{list.map((p, i) => <button key={p.id} aria-label={p.name} title={p.name} aria-pressed={i === detail}
            onClick={() => setDetail(i)}><Avatar repo={p}/></button>)}</div>
        </div>
        <div className="w26-find" key={pick.id}>
          <Avatar repo={pick}/><small>{detail + 1} / {list.length} · {num(pick.stars)} ★ · {option ? "R09" : "R10 #"+examples[detail]!.rank}</small>
          <h3><a href={"https://github.com/" + pick.name} target="_blank" rel="noreferrer">{pick.name} ↗</a></h3>
          <p>{ru ? pick.ru : pick.en}</p>
          <div className="w26-actions"><a className="w26-primary" href={pick.source} target="_blank" rel="noreferrer">{ru ? "Код" : "Source"} ↗</a>
            {!!pick.local && <LinkToRepo name={pick.name} />}</div>
        </div>
      </>;
    }
    case 8: return <Share ru={ru}/>;
    default: return <>
      <div>
        {tag(ru ? "Методика" : "Method")}
        <h2>{ru ? "Что мы видим" : "What we can see"}</h2>
        <p>{ru ? <><strong>Выборка А · R10.</strong> 2 027 самых популярных по звёздам среди найденных публичных репозиториев без форков, созданных с 1 января по 12 декабря 2026 года по UTC.</> :
          <><strong>Sample A · R10.</strong> The 2,027 most starred public non-forks we found that were created January 1 – December 12, 2026 UTC.</>}</p>
        <small>{cutoff} · {study.version}</small>
        {inspectButton(ru ? "Открыть выборку" : "Explore sample")}
        <p>{ru ? <><strong>Выборка Б · R09.</strong> Каталог из 2 027 репозиториев разных лет, отобранных по темам и уровням популярности. В обе выборки попали {study.overlap} проектов.</> :
          <><strong>Sample B · R09.</strong> A catalog of 2,027 repositories from different years selected across topics and popularity bands. The samples share {study.overlap} projects.</>}</p>
        <div className="w26-actions"><Link className="w26-primary" to={personalEntry}>{ru ? "А каким был ваш 2026?" : "What about your 2026?"} <span>→</span></Link></div>
      </div>
      <div className="w26-notes">
        <h3>{ru ? "Выборка А" : "Sample A"} · <a href="https://docs.github.com/en/rest/search/search#search-repositories" target="_blank" rel="noreferrer">GitHub Search ↗</a></h3>
        <p>{ru ? `Два прохода по ${study.receipt.B.days} дням. Во втором ${study.receipt.B.leaves} полных страниц и ${num(study.receipt.B.unique)} кандидатов. Порог — ${num(study.receipt.cut)} звёзд. При равенстве первым идёт меньший ID. Индекс меняется, полнота всего GitHub неизвестна.` :
          `Two sweeps over ${study.receipt.B.days} days. The second returned ${num(study.receipt.B.unique)} candidates in ${study.receipt.B.leaves} complete pages. Cutoff ${num(study.receipt.cut)} stars, lower ID wins ties. The index is mutable and GitHub-wide coverage is unknown.`}</p>
        <h3>{ru ? "Метки и лицензии" : "Tags and licenses"}</h3>
        <p>{ru ? "В А учитываем точные метки ИИ вроде llm и claude-code на дату среза. Одной ai или mcp недостаточно. В знаменателе вся группа." :
          "A uses snapshot tags such as llm and claude-code. A lone ai or mcp is ambiguous. The denominator is the entire group."}</p>
        <p>{ru ? "Сверили SPDX со списком OSI отдельно для каждой выборки. Совпали метаданные у" :
          "We independently matched SPDX metadata against the OSI list for each sample."}{" "}
          {ru ? `${num(checks.osi[0]!)} из 2 027 в А и ${num(checks.osi[1]!)} из 2 027 в Б. Код не проверяли.` :
            `A had ${num(checks.osi[0]!)} of 2,027 matches and B had ${num(checks.osi[1]!)} of 2,027. Code was not audited.`}</p>
        <PopularityCheck ru={ru} report={report}/>
        <h3><a href="https://huggingface.co/datasets/ossinsight/github-events#known-gaps" target="_blank" rel="noreferrer">OSSInsight ↗</a> · <a href="https://clickhouse.com/docs/getting-started/playground" target="_blank" rel="noreferrer">ClickHouse ↗</a></h3>
        <p>{ru ? "WatchEvent по обоим архивам за январь–ноябрь 2026 года и PushEvent по 995 проектам Б помогают оценить сопоставимость источников." :
          "Archive-wide WatchEvent counts for January–November 2026 and PushEvent rows for 995 projects from B help check source comparability."}</p>
        <a className="w26-text" href="https://github.com/zinverno/github-radar/releases/tag/v0.1.0-beta.6" target="_blank" rel="noreferrer">
          {ru ? "Данные и скрипты проверки" : "Verification data and scripts"} ↗
        </a>
      </div>
    </>;
  }
}

function LinkToRepo({ name }: {name: string}) {
  return <a className="w26-text" href={"/repositories/" + name}>Radar →</a>;
}
