import { useState } from "react";
import taxonomy from "./taxonomy.json";
import records from "./records.json";

export type Selection = { start?: number; depth?: number; filtered?: boolean; field?: "raw" | "normalized" | "language"; term?: string; pair?: string[]; osi?: boolean; month?: string; ai?: string; title?: string };
const limit = 20;

export default function IndexList({ selection, ru }: {selection: Selection; ru: boolean}) {
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(0);
  const { start = 1, depth = records.length, filtered, field, term, pair, osi, month, ai } = selection;
  const aliases: Record<string,string> = taxonomy.aliases;
  const matches = records.slice(start - 1, depth).filter(r =>
    (!filtered || r.ai !== "AI") &&
    (!term || (field === "language" ? r.language === term : r.tags.split(" ").some(t =>
      (field === "normalized" && Object.hasOwn(aliases,t) ? aliases[t] : t) === term))) &&
    (!pair || pair.every(t => r.tags.split(" ").includes(t))) && (!osi || r.osi) &&
    (!month || r.created.startsWith(month)) && (!ai || r.ai === ai) &&
    [r.name, r.tags, r.language, r.license].join(" ").toLowerCase().includes(search.trim().toLowerCase()));
  const label = ru ? "Проект, тег, язык, лицензия" : "Project, tag, language, license";
  return <div className="w26-list">
    <small>{ru ? "Выборка А · Рейтинг R10" : "Sample A · R10 ranking"}</small>
    <h2>{[start > 1 ? start + "–" + depth : "Top " + depth, osi && "OSI", term, filtered && (ru ? "Без явных меток ИИ" : "Explicit AI excluded"), pair?.join(" + "), month, selection.title].filter(Boolean).join(" · ")}</h2>
    <input type="search" aria-label={label} placeholder={label} value={search}
      onChange={e => { setSearch(e.target.value); setPage(0); }}/>
    <div className="w26-pages">
      <button disabled={!page} onClick={() => setPage(page - 1)} aria-label={ru ? "Назад" : "Previous"}>←</button>
      <span aria-live="polite">{matches.length ? (page * limit + 1) + "–" + Math.min(matches.length, (page + 1) * limit) +
        (ru ? " из " : " of ") + matches.length : ru ? "Нет совпадений" : "No results"}</span>
      <button disabled={(page + 1) * limit >= matches.length} onClick={() => setPage(page + 1)} aria-label={ru ? "Дальше" : "Next"}>→</button>
    </div>
    <div className="w26-results" key={page + search} tabIndex={0} role="region" aria-label={ru ? "Результаты" : "Results"}>
      {matches.slice(page * limit, (page + 1) * limit).map(row => !row.name
        ? <article key={row.rank}>#{row.rank} · {ru ? "Проект скрыт" : "Project withheld"}</article>
        : <article key={row.rank}>
        <a href={"https://github.com/" + row.name} target="_blank" rel="noreferrer">#{row.rank} · {row.name} ↗</a>
        {!!row.local && <a href={"/repositories/" + row.name}>Radar</a>}
        <small>{row.stars.toLocaleString(ru ? "ru" : "en")} ★ · {row.created} · {[row.language, row.license].map(s =>
          s === "Unknown" && ru ? "нет данных" : s).join(" · ")}</small>
        {row.tags && <small>{row.tags}</small>}
      </article>)}
    </div>
  </div>;
}
