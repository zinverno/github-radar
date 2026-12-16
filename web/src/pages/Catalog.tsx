import { useContext, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Loading, ErrorState } from "../components/basic";
import { FieldArt } from "../components/IdenticonField";
import { Identicon } from "../components/Identicon";
import { api } from "../lib/api";
import { CatalogOnly } from "../lib/deployment";
import { useI18n } from "../lib/language";
import { useAsync } from "../lib/useAsync";
import "./catalog.css";

type Page = "home" | "projects" | "map" | "pairs" | "report";
type Count = [string, number];
interface Summary {
  a: number;
  b: number;
  both: number;
  union: number;
  end: string;
  preview: boolean;
  semanticAcross: number;
  index: string;
  method?: string;
  rules?: string;
  analysis?: string;
  analyzed?: string;
  dimensions?: number;
  partial?: boolean;
  textCoverage?: number;
  passages?: {count: number};
  reviewedBy?: string;
}
interface Overview {
  textSearch?: boolean;
  revision: string;
  positions: Record<string, [number, number]>;
  summary: Summary;
  titles: Record<string, [string, string]>;
  areas: Count[];
  pairs: Count[];
  examples?: Record<string, string>;
}
type Evidence = { line: number; quote: string };
interface Row {
  area?: string;
  suggested?: boolean;
  indexed?: boolean;
  role: string;
  roleOrigin?: "automatic" | "checked" | "disputed";
  verifiedFields?: string[];
  automaticFields?: string[];
  disputedFields?: string[];
  matchLine?: number;
  descriptions?: [string, string];
  analysisStatus?: string;
  partialRead?: boolean;
  reviewed?: boolean;
  reasonCode?: string;
  analyzed?: string;
  taskQuotes?: Record<string, string>;
  interactions?: Record<string, Evidence>;
  basis?: Record<string, Evidence>;
  relations?: Record<string, string>;
  toolClaims?: Record<string, Record<string, Evidence>>;
  product?: string;
  tech?: Record<string, number>;
  id: number;
  name: string;
  stars: number;
  a: number | null;
  b: number | null;
  language: string | null;
  intro: string | null;
  status: string;
  tasks: Record<string, number> | string[];
  tags?: string[];
  lines?: Record<string, string>;
  path?: string;
  commit?: string;
  score?: number;
  sides?: [number, number] | null;
}
type Figures = Record<string, number> & {
  fields?: Record<string,number>;
  automaticFields?: Record<string,number>;
  disputedFields?: Record<string,number>;
};
type Stats = {
  n: number;
  author: Figures;
  extended: Figures;
  sources: Figures;
  languages: Count[];
  vectors: number;
};
interface Result {
  revision: string;
  total: number;
  items: Row[];
  groups?: Count[];
  clusters?: [number, string, number][];
  focus?: Row;
  seed?: Row;
  hypothetical?: boolean;
  semantic?: boolean;
  floor?: number;
  summary?: { statistics: Record<string, Stats> };
}

function Numbers({ s }: { s: Summary }) {
  const { ru, plain } = useI18n();
  const ratio = (n: number) => (n ? ((100 * s.both) / n).toFixed(2) + "%" : "—");
  return (
    <section className="r-counts">
      {[
        [ru ? "Топ 2026" : "Top 2026", s.a],
        ["Radar", s.b],
        [ru ? "В обоих" : "In both", s.both],
        [ru ? "Уникальные ID" : "Unique IDs", s.union],
      ].map(([k, v]) => (
        <div key={k}>
          <small>{k}</small>
          <strong>{plain(Number(v))}</strong>
        </div>
      ))}
      <p>
        {ru ? "Доля общих проектов" : "Shared projects"} · A {ratio(s.a)} · B {ratio(s.b)} · Jaccard{" "}
        {ratio(s.union)}
      </p>
    </section>
  );
}
function fields(ru: boolean): Record<string,string> {
  return {
    purpose: ru ? "Назначение" : "Purpose", product: ru ? "Тип" : "Type",
    role: ru ? "Роль ИИ" : "AI role", rationale: ru ? "Обоснование" : "Reason",
    ru: "RU", en: "EN", technology: ru ? "Технологии" : "Technology",
    aiFeature: ru ? "Функция ИИ" : "AI feature", directions: ru ? "Направления" : "Domains",
    tasks: ru ? "Задачи" : "Tasks", interactions: ru ? "Взаимодействия" : "Interactions",
    claude: "Claude Code", codex: "Codex",
  };
}
function Statistics({ data, info }: { data: Result; info: Overview }) {
  const { ru } = useI18n();
  const fieldNames = fields(ru);
  return (
    <>
      <Numbers s={info.summary} />
      <div className="actions">
        <Link to="/wrapped/2026/report/start">beta.6 · 12.12.2026 · R10</Link>
        <Link to="/wrapped/2026/personal">{ru ? "Личные итоги" : "Personal year"}</Link>
        <a href={"/api/v1/catalog/report?rev=" + info.revision + "&export=true"} download="radar.json">
          JSON ↓
        </a>
      </div>
      <div className="actions">
        <Link to="/repositories?group=a">{ru ? "Лидеры по звёздам" : "Star leaders"} →</Link>
        <Link to="/wrapped/2026">{ru ? "История beta.6" : "beta.6 story"}</Link>
      </div>
      <p>
        {ru
          ? "А — по звёздам, создание с 1 января. Б — разные годы и диапазоны звёзд. При равных условиях в Б предпочитаем А."
          : "A ranks repositories created since January 1 by stars. B samples across ages and star bands and favors A on ties."}
      </p>
      <p>
        {info.summary.method === "router" ? (
          <>
            {info.summary.analysis} · {info.summary.analyzed?.slice(0, 10)} UTC
            <br />
            {ru
              ? "Анализ описывает функции продукта. По README нельзя судить об использовании ИИ авторами."
              : "README analysis describes product features. It cannot establish authors’ use of AI."}
          </>
        ) : ru ? (
          "Правила по фрагментам README дают предварительную оценку. Упоминание не доказывает использование инструмента."
        ) : (
          "README patterns give provisional estimates. Mentions do not prove usage."
        )}
      </p>
      {info.summary.partial && (
        <p>{ru
          ? "Доли рассчитаны среди карточек с видимой ролью. По этому пилоту нельзя оценить долю ИИ во всём каталоге."
          : "Shares cover cards with a visible role. This pilot cannot estimate the AI share of the entire catalog."}</p>
      )}
      <div className="r-grid">
        {Object.entries(data.summary!.statistics).map(([key, s]) => (
          <section key={key} className="card card-body">
            <h2>
              {key === "a"
                ? ru
                  ? "Топ 2026"
                  : "Top 2026"
                : key === "b"
                  ? "Radar"
                  : ru
                    ? "Все уникальные ID"
                    : "All unique IDs"}{" "}
              · {s.n}
            </h2>
            <p>
              {ru ? "Соседи по README · векторы" : "README neighbors · vectors"} {s.vectors}/{s.n}
              <br />
              README {s.sources.author ?? 0} · {ru ? "По коду" : "From code"} {s.sources.synthetic ?? 0} ·{" "}
              {ru ? "Без подтверждения" : "Unconfirmed"}{" "}
              {(s.sources.insufficient ?? 0) + (s.sources.pending ?? 0) + (s.sources.alternate ?? 0)} ·{" "}
              {ru ? "Ошибки и ограничения" : "Errors and limits"}{" "}
              {s.n -
                s.extended.n! -
                (s.sources.insufficient ?? 0) -
                (s.sources.pending ?? 0) -
                (s.sources.alternate ?? 0)}
            </p>
            {[s.author, s.extended].map((v, i) => (
              <div className="r-method" key={i}>
                <h3>
                  {i
                    ? ru
                      ? "С восстановленными"
                      : "Including reconstructed"
                    : ru
                      ? "Авторские README"
                      : "Author READMEs"}
                </h3>
                {v.fields && (
                  <details>
                    <summary>
                      {ru ? "Покрытие полей · получено карточек" : "Field coverage · cards received"} {v.technical}/{v.n}
                    </summary>
                    <p>{v.automaticFields ? (ru
                      ? "Проекты по полям. Порядок чисел — сверено Codex / автоматически / скрыто. Проект с несколькими значениями может входить в несколько колонок."
                      : "Projects by field. Counts show checked by Codex / automatic / hidden. Multi-value fields can appear in more than one column.")
                      : (ru ? "Проекты с проверенным полем. Для инструментов учитываем и проверенное отсутствие названия." : "Projects with reviewed fields. Tool coverage includes checked absences.")}</p>
                    {Object.entries(fieldNames).map(([field,label]) => (
                      <div className="r-bar" key={field}>
                        <span>{label}</span>
                        <meter min={0} max={v.n} value={v.fields?.[field] ?? 0} />
                        <b>{v.fields?.[field] ?? 0}{v.automaticFields && <> / {v.automaticFields[field] ?? 0} / {v.disputedFields?.[field] ?? 0}</>}</b>
                      </div>
                    ))}
                  </details>
                )}
                <b>
                  {ru ? "Основная тема — ИИ" : "AI as main purpose"} · {v.primary}/{v.analyzed ?? v.n}{" "}
                  {(v.analyzed ?? v.n)
                    ? "(" + ((100 * v.primary!) / (v.analyzed ?? v.n!)).toFixed(2) + "%)"
                    : ""}
                </b>
                <p>
                  {ru ? "Функция ИИ" : "AI feature"} {v.auxiliary} ·{" "}
                  {ru
                    ? "Иная основная задача, AI-функции в описании не заявлены"
                    : "Other purpose, no AI features described"}{" "}
                  {v.other} · {ru ? "Неясно" : "Unknown"} {v.unknown}
                  {v.missing !== undefined && (
                    <>
                      {" "}
                      · {ru ? "Разобрано" : "Analyzed"} {v.analyzed}/{v.n} ·{" "}
                      {ru ? "В ожидании" : "Pending"} {v.missing}{" "}
                      {v.disputed ? (ru ? "· Оспорено " : "· Disputed ") + v.disputed : ""}{" "}
                      {v.failed ? (
                        <>· {i === 1 ? (
                          <Link to={"/repositories?group=" + key + "&role=failed"}>
                            {ru ? "Ошибки анализа" : "Failed analyses"} · {v.failed}
                          </Link>
                        ) : (ru ? "Ошибки " : "Failed ") + v.failed}</>
                      ) : null} ·{" "}
                      {ru ? "Роль ИИ неоднозначна" : "AI role unclear"} {v.ambiguous}
                    </>
                  )}
                </p>
                <p>
                  {ru ? "Метки R10 на тех же ID" : "R10 tags on same IDs"} {v.comparedTags ?? v.tags}/
                  {v.analyzed ?? v.n} · +{v.gained} / −{v.lost}*
                </p>
                <p>
                  {ru ? "Упоминания / поддержка" : "Mentions / support"} · Claude Code {v.claude}/
                  {v.claudeSupport} · Codex {v.codex}/{v.codexSupport} · ∩ {v.mentionsBoth}/{v.supportsBoth}
                </p>
              </div>
            ))}
            <small>
              {ru
                ? "* Новые основные ИИ / явная иная тема вместо метки ИИ. Неясные случаи остаются отдельно."
                : "* New primary AI / tagged AI with another purpose. Unknown cases remain separate."}
            </small>
            <h3>
              {ru ? "Основной язык GitHub" : "GitHub primary language"} · n={s.n}
            </h3>
            {s.languages.slice(0, 8).map(([lang, n]) => (
              <div key={lang} className="r-bar">
                <span>{lang}</span>
                <meter min={0} max={s.n} value={n} />
                <b>{n}</b>
              </div>
            ))}
          </section>
        ))}
      </div>
      <p>
        {ru
          ? "Разные ID между А и Б с близким текстом в списках соседей"
          : "Distinct cross-sample ID pairs in text neighborhoods"}{" "}
        · {info.summary.semanticAcross}
      </p>
    </>
  );
}

function Pick({ name, group, rev, initial }: { name: string; group: string; rev: string; initial: string }) {
  const { ru } = useI18n();
  const [query, change] = useState(initial);
  const { data } = useAsync([rev, group, query], () =>
    query.trim().length < 2
      ? Promise.resolve(null)
      : api<Result>("/catalog/projects?" + new URLSearchParams({ q: query, rev, group })),
  );
  return (
    <label>
      {name === "left" ? "A" : "B"}{" "}
      <input
        list={"r-" + name}
        value={query}
        onChange={(e) => change(e.target.value)}
        placeholder={ru ? "Имя проекта" : "Project name"}
      />
      <datalist id={"r-" + name}>
        {data?.items.map((r) => (
          <option key={r.id} value={r.name + " #" + r.id} />
        ))}
      </datalist>
      <input type="hidden" name={name} value={query.match(/(?:^|#)(\d+)$/)?.[1] ?? ""} />
    </label>
  );
}

export default function Catalog({ page }: { page: Page }) {
  const { ru } = useI18n();
  const [params, set] = useSearchParams();
  const group = params.get("group") ?? "all";
  const { data, error, loading, reload } = useAsync(["catalog", group], () =>
    api<Overview>("/catalog?group=" + encodeURIComponent(group)),
  );
  if (loading) return <Loading />;
  if (error || !data) return <ErrorState error={error ?? new Error()} onRetry={reload} />;
  const s = data.summary;
  const heading = {
    home: ru ? "Найдите проект по задаче" : "Find a project by task",
    map: ru ? "Карта проектов" : "Project map",
    projects: ru ? "Проекты" : "Projects",
    pairs: ru ? "Пересечения" : "Intersections",
    report: ru ? "Итоги 2026" : "2026 report",
  }[page];
  return (
    <div className="r11">
      <div className="eyebrow">
        {s.method === "router" ? s.rules?.toUpperCase() ?? "R11.1" : "R11"} · {s.end} UTC · {data.revision.slice(0, 10)}{" "}
        {s.partial && <strong>{ru ? "· Пилот, неполное покрытие " : "· Pilot, partial coverage "}</strong>}
        {s.preview && (ru ? "· Предварительный срез, есть пробелы поиска" : "· Preview, search gaps remain")}
      </div>
      {page === "home" ? (
        <>
          <section className="hero">
            <FieldArt />
            <div className="hero-copy">
              <h1>{heading}</h1>
              <p>
                {ru
                  ? "Сравните назначение проектов по фрагментам README. Проверьте сходство по исходному тексту."
                  : "Explore projects through README excerpts. Check similarities against the original text."}
              </p>
              <div className="actions">
                <Link className="button primary" to="/ecosystem">
                  {ru ? "Открыть карту" : "Open map"} →
                </Link>
                <Link className="button" to="/bridges">
                  {ru ? "Пересечения" : "Intersections"}
                </Link>
                {data.textSearch && (
                  <Link className="button" to="/repositories?semantic=true">
                    {ru ? "Поиск по смыслу" : "Semantic search"}
                  </Link>
                )}
                <Link to="/statistics/2026">{ru ? "Итоги 2026" : "2026 report"} →</Link>
              </div>
            </div>
          </section>
          <Numbers s={s} />
        </>
      ) : (
        <h1>{heading}</h1>
      )}
      {s.partial && s.method === "router" && (
        <p>
          {ru
            ? "Роль ИИ и поддержку инструментов оценила модель. Точность не подтверждена. Сверяйте выводы с README."
            : "AI role and tool support are model estimates. Their accuracy is unverified. Verify them in the README."}
        </p>
      )}
      {page !== "report" && (
        <nav className="actions" aria-label={ru ? "Состав" : "Sample"}>
          {[
            ["b", "Radar", s.b],
            ["a", ru ? "Топ 2026" : "Top 2026", s.a],
            ["both", ru ? "В обоих" : "In both", s.both],
            ["all", ru ? "Все" : "All", s.union],
          ].map(([id, label, n]) => (
            <button
              key={id}
              className={"button " + (group === id ? "primary" : "")}
              aria-pressed={group === id}
              onClick={() => set({ group: String(id) })}
            >
              {label} · {n}
            </button>
          ))}
          {page !== "map" && <Link to={"/ecosystem?group=" + group}>{ru ? "Карта" : "Map"}</Link>}
          <Link to={"/statistics/2026?group=" + group}>{ru ? "Статистика" : "Statistics"}</Link>
        </nav>
      )}
      <View page={page} info={data} group={group} key={params.toString()} />
    </div>
  );
}

function View({ page, info, group }: { page: Page; info: Overview; group: string }) {
  const { ru } = useI18n();
  const catalogOnly = useContext(CatalogOnly);
  const [params, set] = useSearchParams();
  const rev = info.revision;
  const dense = info.summary.method === "router";
  const origins = {
    automatic: ru ? "Оценка модели" : "Model estimate",
    checked: ru ? "Сверено Codex" : "Checked by Codex",
    disputed: ru ? "Спорная роль" : "Disputed role",
  };
  const names = fields(ru);
  const labels = (items: string[]) =>
    [...new Set(items.map(item => names[item.split(".")[0]!] ?? item))].join(", ");
  const method = dense ? info.summary.index : "TF-IDF";
  const roles: Record<string, string> = ru
    ? {
        primary: "Основная тема — ИИ",
        auxiliary: "Дополнительная функция ИИ",
        other: "Иная основная задача, AI-функции в описании не заявлены",
        unknown: "Назначение или роль ИИ неясны",
        pending: "Ожидает анализа",
        failed: "Ошибка анализа",
        disputed: "Роль не подтверждена",
        unavailable: "Недостаточно данных",
      }
    : {
        primary: "AI is the main purpose",
        auxiliary: "Additional AI feature",
        other: "Other purpose, no AI features described",
        unknown: "Unclear purpose or AI role",
        pending: "Awaiting analysis",
        failed: "Analysis failed",
        disputed: "Unverified role",
        unavailable: "Insufficient evidence",
      };
  const relation: Record<string, string> = ru
    ? {
        support: "поддержка",
        comparison: "сравнение",
        mention: "упоминание",
        absent: "не упомянут в отрывках",
        insufficient: "мало контекста",
      }
    : {
        support: "supported",
        comparison: "comparison",
        mention: "mention",
        absent: "not mentioned in excerpts",
        insufficient: "insufficient context",
      };
  const title = (k: string) => info.titles[k]?.[ru ? 0 : 1] ?? k;
  const [list, showList] = useState(false);
  const area = params.get("area") ?? "";
  const id = params.get("id");
  const left = params.get("left") ?? "",
    right = params.get("right") ?? "";
  const pair = page === "pairs";
  const selected = pair && left && right;
  const offset = Number(params.get("offset") ?? 0);
  const projectMode = params.get("kind") === "projects";
  const request = new URLSearchParams(params);
  request.set("rev", rev);
  request.set("group", group);
  const endpoint = page === "report" ? "report" : pair ? "intersections" : id ? "project" : "projects";
  const skip = (pair && !selected) || page === "home" || (page === "map" && !area && !id);
  const { data, error, loading } = useAsync([rev, endpoint, request.toString()], () =>
    skip ? Promise.resolve(null) : api<Result>("/catalog/" + endpoint + "?" + request),
  );
  const link = (updates: Record<string, string>, path = "") => {
    const p = new URLSearchParams(params);
    p.delete("offset");
    for (const [k, v] of Object.entries(updates))
      if (v) p.set(k, v);
      else p.delete(k);
    return path + "?" + p;
  };
  const map = (n: number) => "/ecosystem?group=" + group + "&id=" + n;
  const options = Object.keys(info.titles).filter((k) => k !== "unclassified");
  const suggestions = (
    <div className="r-grid">
      {info.pairs.slice(0, 8).map(([key, count]) => {
        const [a, b] = key.split("/");
        return (
          <Link
            key={key}
            className="card r-joint"
            to={"/bridges?group=" + group + "&left=" + a + "&right=" + b}
          >
            <span>
              <strong>
                {title(a!)} × {title(b!)}
              </strong>
              {info.examples?.[key] && <small className="r-example">{info.examples[key]}</small>}
            </span>
            <b>{count} →</b>
          </Link>
        );
      })}
    </div>
  );
  if (page === "home")
    return (
      <>
        <h2>{ru ? "Две задачи в одном README" : "Two tasks in one README"}</h2>
        {suggestions}
      </>
    );
  if (loading && !skip) return <Loading />;
  if (error) return <ErrorState error={error} onRetry={() => window.location.reload()} />;
  if (page === "report" && data) return <Statistics data={data} info={info} />;
  const focus = data?.focus;
  const row = (x: Row, isFocus = false) => {
    const tasks = Array.isArray(x.tasks) ? x.tasks : Object.keys(x.tasks);
    const parts = selected && !data?.hypothetical ? [left, right] : tasks.slice(0, 3);
    const interaction = x.interactions?.[[left, right].sort().join("/")];
    const src = "https://github.com/" + x.name;
    const url =
      x.path && x.commit
        ? src + "/blob/" + x.commit + "/" + x.path.split("/").map(encodeURIComponent).join("/")
        : "";
    return (
      <article className={"card r-item " + (isFocus ? "r-focus" : "")} key={x.id}>
        <div className="r-line">
          <Identicon id={x.id} kind="REPOSITORY" size={32} />
          <h3>
            <Link to={map(x.id)}>{x.name}</Link>
          </h3>
          <small>
            {x.language ?? "—"} · ★ {x.stars}
          </small>
        </div>
        <small>
          {x.a && "A #" + x.a + " · "}
          {x.b && "Radar #" + x.b + " · "}
          {x.status === "author"
            ? "README"
            : x.status === "synthetic"
              ? ru
                ? "Описание восстановлено по коду"
                : "Reconstructed from code"
              : ru
                ? "Недостаточно данных"
                : "Insufficient evidence"}
        </small>
        {x.descriptions?.[ru ? 0 : 1] ? <p>{x.descriptions[ru ? 0 : 1]}</p> : x.intro && <p>{x.intro}</p>}
        {x.matchLine && url && (
          <a href={url + "?plain=1#L" + x.matchLine} target="_blank" rel="noreferrer">
            {ru ? "Похожий фрагмент" : "Matching passage"} · README L{x.matchLine} ↗
          </a>
        )}
        {x.suggested && x.area && <small>{ru ? "Возможная область" : "Suggested area"} · {title(x.area)}</small>}
        {dense && (
          <p>
            <strong>{x.analysisStatus === "disputed" ? (ru ? "Вывод оспорен" : "Disputed finding") : roles[x.role]}</strong>
            {x.roleOrigin && <> · {origins[x.roleOrigin]}</>}
            {data?.seed && <span> · {ru ? "Сходство README" : "README similarity"} {x.score}</span>}
            {data?.semantic && <span> · {ru ? "Сходство с запросом" : "Query similarity"} {x.score}</span>}
            {x.analysisStatus === "invalid" && (ru ? " · ответ отклонён" : " · rejected response")}
            {x.analysisStatus === "rate-limit" && (ru ? " · превышен лимит запросов" : " · rate limited")}
            {x.analysisStatus === "http-error" && (ru ? " · ошибка провайдера" : " · provider error")}
            {x.analysisStatus === "uncertain" && (ru ? " · запрос на проверке" : " · request under review")}
            {x.reasonCode === "ambiguous_ai" &&
              (ru ? " · AI-функция подтверждена" : " · AI feature confirmed")}
            {x.partialRead && (ru ? " · часть README" : " · partial README")}
            {x.reviewed && (ru ? " · повторный разбор" : " · second reading")}
            {x.analyzed && " · " + x.analyzed.slice(0, 10)}
          </p>
        )}
        {x.roleOrigin && (
          <details className="r-origins">
            <summary>{ru ? "Источники полей" : "Field provenance"}
              {x.automaticFields?.length ? (ru ? " · есть оценки модели" : " · includes model estimates") : ""}
            </summary>
            {x.verifiedFields?.length ? <p>{origins.checked} · {labels(x.verifiedFields)}</p> : null}
            {x.automaticFields?.length ? <p>{origins.automatic} · {labels(x.automaticFields)}</p> : null}
            {x.disputedFields?.length ? <p>{ru ? "Скрытые утверждения" : "Hidden claims"} · {labels(x.disputedFields)}</p> : null}
            <small>{ru ? "Codex сверяет утверждения с README. Человек их не проверял." : "Codex checks claims against the README. No human review."}</small>
          </details>
        )}
        {dense && selected && !data?.hypothetical && (
          <p>
            <strong>
              {interaction
                ? ru
                  ? "Одна задача использует другую"
                  : "Tasks interact directly"
                : ru
                  ? "Обе задачи описаны отдельно"
                  : "Both tasks described separately"}
            </strong>
          </p>
        )}
        {interaction && (
          <blockquote>
            <a href={url + "?plain=1#L" + interaction.line}>L{interaction.line} ↗</a> {interaction.quote}
          </blockquote>
        )}
        {isFocus && x.relations && (
          <p>
            {x.product} · {Object.keys(x.tech ?? {}).join(", ")}
            <br />
            Claude Code — {relation[x.relations.claude!]} · Codex — {relation[x.relations.codex!]}
          </p>
        )}
        {isFocus && x.toolClaims && Object.entries(x.toolClaims).flatMap(([tool, claims]) =>
          Object.entries(claims).filter(([kind]) => kind !== x.relations?.[tool]).map(([kind, e]) => (
            <blockquote key={tool + kind}>
              <a href={url + "?plain=1#L" + e.line} target="_blank" rel="noreferrer">
                {tool === "claude" ? "Claude Code" : "Codex"} · {relation[kind]} · L{e.line} ↗
              </a>{" "}
              {e.quote}
            </blockquote>
          ))
        )}
        {isFocus &&
          x.basis &&
          Object.entries(x.basis).map(([field, e]) => (
            <blockquote key={field}>
              <a href={url + "?plain=1#L" + e.line} target="_blank" rel="noreferrer">
                {field === "purpose"
                  ? ru
                    ? "Назначение"
                    : "Purpose"
                  : field === "claude"
                    ? "Claude Code"
                    : field === "ai"
                      ? ru
                        ? "Роль ИИ"
                        : "AI role"
                      : "Codex"}{" "}
                {x.relations?.[field] && relation[x.relations[field]]}{" "}
                · L{e.line} ↗
              </a>{" "}
              {e.quote}
            </blockquote>
          ))}
        {x.sides && (
          <p>
            <Link to={projectMode ? map(Number(left)) : "/ecosystem?group="+group+"&area="+left}>{projectMode ? "A" : title(left)} · {x.sides[0].toFixed(3)}</Link>
            {" × "}
            <Link to={projectMode ? map(Number(right)) : "/ecosystem?group="+group+"&area="+right}>{projectMode ? "B" : title(right)} · {x.sides[1].toFixed(3)}</Link>
            {" · min "}
            {x.score?.toFixed(3)}
          </p>
        )}
        {focus && !isFocus && (
          <p>
            {params.get("layer") === "tags" ? "Jaccard" : method} {x.score} · {ru ? "Общее" : "Shared"} —{" "}
            {(params.get("layer") === "tags"
              ? x.tags?.filter((t) => focus.tags?.includes(t))
              : tasks.filter((k) => Object.hasOwn(focus.tasks, k)).map(title)
            )?.join(", ") || "—"}{" "}
            · {ru ? "Отличия" : "Different"} —{" "}
            {tasks
              .filter((k) => !Object.hasOwn(focus.tasks, k))
              .map(title)
              .join(", ") || "—"}
          </p>
        )}
        {x.lines &&
          parts.map((t) => {
            const n = (x.tasks as Record<string, number>)[t];
            return n && x.lines?.[n] ? (
              <blockquote key={t}>
                <a href={url + "?plain=1#L" + n} target="_blank" rel="noreferrer">
                  {title(t)} · L{n} ↗
                </a>{" "}
                {x.taskQuotes?.[t] ?? x.lines[n]}
              </blockquote>
            ) : null;
          })}
        <div className="actions">
          {!isFocus && <Link to={map(x.id)}>{ru ? "На карте" : "On map"}</Link>}
          {x.indexed && (
            <Link to={"/repositories?group=" + group + "&similarTo=" + x.id}>
              {ru ? "Похожие по README" : "Similar READMEs"}
            </Link>
          )}
          {url && (
            <a href={url} target="_blank" rel="noreferrer">
              README ↗
            </a>
          )}
          <Link to={"/bridges?kind=projects&group=" + group + "&left=" + x.id}>
            {ru ? "Сравнить" : "Compare"}
          </Link>
          <a href={src} target="_blank" rel="noreferrer">
            {ru ? "Открыть GitHub" : "Open GitHub"} ↗
          </a>
        </div>
      </article>
    );
  };
  const size = pair ? 12 : 20;
  return (
    <>
      {pair && (
        <>
          {!selected && suggestions}
          {!projectMode && !data?.hypothetical && (
            <p>
              {ru
                ? "Две отдельные цитаты указывают на совпадение. Проверьте в README, что обе функции реализованы."
                : "Two excerpts suggest a match. Check the README for support for both tasks."}
            </p>
          )}
          <Link to={"?group=" + group + (projectMode ? "" : "&kind=projects")}>
            {projectMode
              ? ru
                ? "Выбрать задачи"
                : "Choose tasks"
              : ru
                ? "Сравнить два проекта"
                : "Compare two projects"}
          </Link>
          <form
            className="r-filters"
            onSubmit={(e) => {
              e.preventDefault();
              const p = new FormData(e.currentTarget);
              set({
                group,
                left: String(p.get("left")),
                right: String(p.get("right")),
                kind: projectMode ? "projects" : "tasks",
              });
            }}
          >
            {(["left", "right"] as const).map((name, i) =>
              projectMode ? (
                <Pick key={name} name={name} group={group} rev={rev} initial={i ? right : left} />
              ) : (
                <label key={name}>
                  {i ? "B" : "A"}{" "}
                  <select name={name} defaultValue={(i ? right : left) || (i ? "notes" : "semantic")}>
                    {options.map((k) => (
                      <option value={k} key={k}>
                        {title(k)}
                      </option>
                    ))}
                  </select>
                </label>
              ),
            )}
            <button className="button primary">{ru ? "Показать" : "Show"}</button>
          </form>
          {selected && !projectMode && info.textSearch && (
            <Link className="button" to={link({ inferred: data?.hypothetical ? "" : "true" })}>
              {data?.hypothetical ? (ru ? "Проверенные совпадения" : "Verified matches") :
                (ru ? "Найти возможные совпадения по тексту" : "Find possible matches by text")}
            </Link>
          )}
          {selected && data?.total === 0 && (
            <>
              {selected && <p>{ru ? "Совпадений нет. Другие пары" : "No matches. Other pairs"}</p>}
              {suggestions}
            </>
          )}
          {data?.hypothetical && (
            <p>
              {projectMode ? (ru ? "Сходство с обоими проектами" : "Similarity to both projects") :
                (ru ? "Сходство с названиями обеих задач · MiniLM" : "Similarity to both task titles · MiniLM")}
              {!projectMode && info.summary.passages && (ru ? " + разделы" : " + passages")} ·
              {ru ? "минимум" : "minimum"} ≥ {data.floor?.toFixed(2)}. {ru ? "Наличие функций не проверено." : "Features are unverified."}
            </p>
          )}
        </>
      )}
      {page === "map" && (
        <>
          <div className="actions">
            {!id && !area && (
              <button className="button" onClick={() => showList(!list)}>
                {list ? (ru ? "Схема" : "Diagram") : ru ? "Список областей" : "Area list"}
              </button>
            )}
            <Link to={"/ecosystem?group=" + group}>{ru ? "Области" : "Areas"}</Link>
            <Link to={"/repositories?group=" + group}>{ru ? "Список" : "List"}</Link>
            <Link to={"/bridges?group=" + group}>{ru ? "Пересечения" : "Intersections"}</Link>
            {!catalogOnly && <Link to="/ecosystem?legacy=1">{ru ? "Граф меток beta.6" : "beta.6 tag graph"}</Link>}
          </div>
          <p>
            {dense ? (
              <>
                {ru
                  ? "Линии связывают задачи одного проекта. Соседи выбраны по косинусной близости README."
                  : "Lines connect tasks in one project. Neighbors use README cosine similarity."}{" "}
                {method} · {info.summary.dimensions}
                {info.textSearch && (ru ? " · Для проектов без подтверждённых задач MiniLM предлагает область по тексту README." : " · MiniLM suggests areas from READMEs when tasks are unverified.")}
              </>
            ) : ru ? (
              "Проект может решать несколько задач. Линии показывают совместные упоминания, соседи выбраны по TF-IDF."
            ) : (
              "Tasks overlap. Lines show co-mentions. Neighbors use TF-IDF."
            )}
          </p>
          {!id && !area && (
            <div className={"r-field" + (!list && info.positions ? " r-diagram" : "")}>
              {!list && info.positions && (
                <svg aria-hidden="true" viewBox="0 0 1120 740" preserveAspectRatio="none">
                  {info.pairs.map(([pair, n]) => {
                    const [a, b] = pair.split("/").map((k) => info.positions[k]!);
                    return (
                      <line
                        key={pair}
                        x1={a![0]}
                        y1={a![1]}
                        x2={b![0]}
                        y2={b![1]}
                        stroke="currentColor"
                        strokeWidth={Math.min(4, Math.sqrt(n) / 4)}
                      />
                    );
                  })}
                </svg>
              )}
              {info.areas.map(([k, n]) => (
                <Link
                  key={k}
                  to={link({ area: k })}
                  style={
                    list || !info.positions
                      ? {}
                      : {
                          left: (100 * info.positions[k]![0]) / 1120 + "%",
                          top: (100 * info.positions[k]![1]) / 740 + "%",
                        }
                  }
                >
                  <i style={{ width: Math.min(50, 14 + Math.sqrt(n)) }} />
                  <span>
                    {title(k)}
                    <b>{n}</b>
                  </span>
                </Link>
              ))}
            </div>
          )}
          {area && !id && (
            <>
              <h2>{title(area)}</h2>
              {!!data?.clusters?.length && area !== "unclassified" && (
                <div>
                  <h3>{ru ? "Группы близких текстов" : "Text clusters"}</h3>
                  <div className="actions">
                    <Link to={link({ cluster: "" })}>{ru ? "Все" : "All"}</Link>
                    {data.clusters.map(([i, name, n]) => (
                      <Link key={i} to={link({ cluster: String(i) })}>
                        {name} · {n}
                      </Link>
                    ))}
                  </div>
                </div>
              )}
              <div className="actions">
                {data?.groups?.map(([k, n]) => (
                  <Link key={k} to={"/bridges?group=" + group + "&left=" + area + "&right=" + k}>
                    {title(k)} · {n}
                  </Link>
                ))}
              </div>
            </>
          )}
          {focus && (
            <>
              {row(focus, true)}
              <h2>{ru ? "Соседи" : "Neighbors"}</h2>
              {!!data?.items.length && (
                <div className="r-orbit" aria-label={ru ? "Окрестность проекта" : "Project neighborhood"}>
                  <strong>{focus.name}</strong>
                  <svg aria-hidden="true" viewBox="0 0 100 100" preserveAspectRatio="none">
                    {data.items.slice(0, 8).map((x, i) => {
                      const a = (Math.PI * 2 * i) / Math.min(8, data.items.length);
                      return (
                        <line
                          key={x.id}
                          x1="50"
                          y1="50"
                          x2={50 + 36 * Math.cos(a)}
                          y2={50 + 38 * Math.sin(a)}
                          stroke="currentColor"
                          strokeWidth=".35"
                        />
                      );
                    })}
                  </svg>
                  {data.items.slice(0, 8).map((x, i) => {
                    const a = (Math.PI * 2 * i) / Math.min(8, data.items.length);
                    return (
                      <Link
                        key={x.id}
                        to={map(x.id)}
                        style={{ left: 50 + 36 * Math.cos(a) + "%", top: 50 + 38 * Math.sin(a) + "%" }}
                      >
                        {x.name}
                      </Link>
                    );
                  })}
                </div>
              )}
              <div className="actions">
                <Link to={link({ layer: params.get("layer") === "tags" ? "" : "tags" })}>
                  {params.get("layer") === "tags" ? "README" : ru ? "По меткам" : "Exact tags"}
                </Link>
                {["different", "rare"].map((k, i) => (
                  <button
                    key={k}
                    className="button"
                    aria-pressed={params.has(k)}
                    onClick={() => set(link({ [k]: params.has(k) ? "" : "true" }))}
                  >
                    {i ? "< 1 000 ★" : ru ? "Другой язык программирования" : "Different language"}
                  </button>
                ))}
              </div>
              {!data?.items.length && (
                <p>{ru ? "Соседи в этом срезе не найдены" : "No neighbors in this slice"}</p>
              )}
            </>
          )}
        </>
      )}
      {data?.seed && (
        <p>
          {ru ? "Ближайшие по смыслу к " : "Similar in meaning to "}
          <Link to={map(data.seed.id)}>{data.seed.name}</Link> · {method} ·{" "}
          <Link to={link({ similarTo: "" })}>{ru ? "Снять фильтр сходства" : "Clear similarity filter"}</Link>
        </p>
      )}
      {page === "projects" && (
        <form
          key={params.toString()}
          className="r-filters"
          onSubmit={(e) => {
            e.preventDefault();
            const p = new FormData(e.currentTarget);
            set(
              link({
                q: String(p.get("q")).trim(),
                semantic: p.has("semantic") ? "true" : "",
                similarTo: p.has("semantic") ? "" : params.get("similarTo") ?? "",
                role: String(p.get("role") ?? ""),
                origin: String(p.get("origin") ?? ""),
                language: String(p.get("language")),
                ceiling: String(p.get("ceiling") || ""),
                indexed: p.has("indexed") ? "true" : "",
              }),
            );
          }}
        >
          <label>
            {ru ? "Имя, задача или описание" : "Name, task or description"} <input type="search" name="q" maxLength={100} defaultValue={params.get("q") ?? ""} />
          </label>
          {info.textSearch && (
            <label>
              <input type="checkbox" name="semantic" defaultChecked={params.get("semantic") === "true"} />
              {ru ? "По смыслу" : "By meaning"} · MiniLM{info.summary.passages && (ru ? " + разделы" : " + passages")}
            </label>
          )}
          <label>
            {ru ? "Роль ИИ" : "AI role"}
            <select name="role" defaultValue={params.get("role") ?? ""}>
              <option value="">{ru ? "Все" : "All"}</option>
              {Object.entries(roles).map(([k, label]) => <option value={k} key={k}>{label}</option>)}
            </select>
          </label>
          {info.summary.passages && (
            <label>
              {ru ? "Источник роли" : "Role source"}
              <select name="origin" defaultValue={params.get("origin") ?? ""}>
                <option value="">{ru ? "Все" : "All"}</option>
                {Object.entries(origins).map(([k,label]) => <option value={k} key={k}>{label}</option>)}
              </select>
            </label>
          )}
          <label>
            {ru ? "Язык" : "Language"} <input name="language" defaultValue={params.get("language") ?? ""} />
          </label>
          <label>
            ★ ≤ <input type="number" min={0} name="ceiling" defaultValue={params.get("ceiling") ?? ""} />
          </label>
          <label>
            <input type="checkbox" name="indexed" defaultChecked={params.get("indexed") === "true"} />
            {ru ? "В индексе README" : "In the README index"}
          </label>
          <button className="button primary">{ru ? "Найти" : "Search"}</button>
        </form>
      )}
      {page === "projects" && info.textSearch && (
        <small>
          {info.summary.passages
            ? (ru ? "Локальный поиск по всем разделам README. Фрагментов " : "Local search across all README sections. Passages ") + info.summary.passages.count + " · "
            : ru ? "Поиск по смыслу работает локально по началу README. Проиндексировано" : "Semantic search runs locally on README openings. Indexed"} {info.summary.textCoverage}/{info.summary.union}
          {" · "}<Link to={"/repositories?group="+group}>{ru ? "Сбросить фильтры" : "Reset filters"}</Link>
        </small>
      )}
      {data && (
        <>
          {data.total != null && (
            <h2>
              {ru ? "Проекты" : "Projects"} · {data.total}
            </h2>
          )}
          <div className="r-grid">{data.items.map((x) => row(x))}</div>
          <div className="actions">
            {offset > 0 && (
              <Link to={link({ offset: String(Math.max(0, offset - size)) })}>← {ru ? "Назад" : "Back"}</Link>
            )}
            {offset + size < data.total && (
              <Link to={link({ offset: String(offset + size) })}>{ru ? "Дальше" : "Next"} →</Link>
            )}
          </div>
        </>
      )}
    </>
  );
}
