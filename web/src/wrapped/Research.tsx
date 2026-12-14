import { useState } from "react";
import checks from "./checks.json";
import study from "./study.json";

type Props = { ru: boolean; report: boolean };

function decimal(ru: boolean, value: number, digits = 1) {
  return value.toLocaleString(ru ? "ru" : "en", { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

export function ReadmeCheck({ ru, report }: Props) {
  const { before, after, interval } = checks.audit;
  const total = before.reduce((a, b) => a + b);
  const kept = after.reduce((a, b) => a + b);
  const share = decimal(ru, (100 * after[0]!) / kept) + "%";
  const labels = ru ? ["ИИ", "Другие темы", "Смешанные"] : ["AI", "Other topics", "Mixed"];
  return (
    <details className="w26-check" open={report}>
      <summary>{ru ? "Что пропустил фильтр? Проверка 100 README" : "What did the filter miss? 100 READMEs"}</summary>
      <small>
        {ru
          ? "Из выборки А случайно взяли 100 проектов без повторов. Фильтр R10 исключил 37 с явными метками ИИ (серый сегмент)."
          : "We drew 100 projects at random without replacement from sample A. R10 excluded 37 with explicit AI tags (gray segment)."}
      </small>
      <div className="w26-check-bar" aria-hidden="true">
        {[total - kept, ...after].map((n, i) => <i key={i} style={{ flex: n }} />)}
      </div>
      <table>
        <thead><tr>
          <th scope="col">README</th>
          <th scope="col">{ru ? "Было" : "Before"} {total}</th>
          <th scope="col">{ru ? "Убрали" : "Out"} {total - kept}</th>
          <th scope="col">{ru ? "Осталось" : "Left"} {kept}</th>
        </tr></thead>
        <tbody>{labels.map((label, i) => (
          <tr key={i}>
            <th scope="row"><i />{label}</th>
            <td>{before[i]}</td><td>{before[i]! - after[i]!}</td><td>{after[i]}</td>
          </tr>
        ))}</tbody>
      </table>
      <small>
        {ru
          ? <><strong>26 из 63 ({share})</strong> оставшихся проектов посвящены ИИ по README. Из 32 проектов другой тематики фильтр не исключил ни одного. Для смешанных проектов ошибки не считали.</>
          : <><strong>26 of the 63 left ({share})</strong> focus on AI according to their READMEs. The filter excluded none of the 32 other projects. Mixed projects were scored separately.</>}
      </small>
      <small>
        {ru ? "README разметил ChatGPT без независимых экспертов. Для 61 из 100 проектов 95%-й интервал Уилсона составляет" :
          "ChatGPT classified the READMEs without independent experts. For 61/100 the 95% Wilson interval is"}{" "}
        {interval.map(x => decimal(ru, x)).join("–")}%.{" "}
        {ru ? "Он не учитывает ошибки разметки. Эта проверка не меняет 750 из 2 027 по словарю и не измеряет долю ИИ на GitHub." :
          "It excludes labeling error. This check leaves the 750 of 2,027 tag matches unchanged and cannot estimate the AI share of GitHub."}{" "}
        {ru ? "Seed отбора" : "Selection seed"} 20261214.
      </small>
    </details>
  );
}

export function TagCheck({ ru, report }: Props) {
  const methods = ru ? ["Исходные теги", "Словарь R10", "Варианты написания", "Семейства тегов"] :
    ["Raw tags", "R10 dictionary", "Spelling variants", "Tag families"];
  return (
    <details className="w26-check" open={report}>
      <summary>{ru ? "Claude Code или AI Agents?" : "Claude Code or AI Agents?"}</summary>
      <small>{ru ? "Все 2 027 проектов выборки А. В каждом столбце проект учитывается не более одного раза." :
        "All 2,027 projects in sample A. Each project counts at most once per column."}</small>
      <table>
        <thead><tr><th scope="col">{ru ? "Метод" : "Method"}</th><th scope="col">Claude Code</th><th scope="col">AI Agents</th></tr></thead>
        <tbody>{checks.tags.map(([claude, agents], i) => (
          <tr key={i}><th scope="row">{methods[i]}</th><td>{claude}</td><td>{agents}</td></tr>
        ))}</tbody>
      </table>
      <small>
        {ru ? "Словарь R10 объединяет ai-agent и ai-agents. В третьей строке также объединены claude-code и claudecode. В четвёртой для обеих групп добавлены теги с продолжением через дефис." :
          "R10 groups ai-agent with ai-agents. Row three also groups claude-code with claudecode. Row four adds hyphenated suffixes to both groups."}
      </small>
      <small><strong>{ru ? "Лидер зависит от правил подсчёта. 377 и 376 — практически ничья." :
        "The leader depends on how tags are grouped. 377 vs 376 is effectively a tie."}</strong></small>
    </details>
  );
}

export function ArchiveNote({ ru }: { ru: boolean }) {
  const oct = study.watch[9]!;
  const ratio = decimal(ru, oct.oss / oct.ch);
  return (
    <small>
      {ru ? "WatchEvent — записи о постановке звёзд во всём доступном архиве. Подсчёт не ограничен выборками А и Б. Снятие звёзд не учитывается." :
        "WatchEvent records stars added across each available archive, unrestricted by samples A and B. Unstars are unobserved."}{" "}
      {ru ? `В октябре 2026 года в OSSInsight в ${ratio} раза больше записей, чем в ClickHouse.` :
        `In October 2026 OSSInsight recorded ${ratio}× as many rows as ClickHouse.`}
    </small>
  );
}

export function PushHistory({ ru }: { ru: boolean }) {
  const [selected, setSelected] = useState(21);
  const max = Math.max(...checks.push);
  const label = (i: number) => {
    const month = String(i % 12 + 1).padStart(2, "0");
    return `${i < 12 ? 2025 : 2026}-${month} · ${checks.push[i]!.toLocaleString(ru ? "ru" : "en")}`;
  };
  return (
    <figure className="w26-push">
      <h3>{ru ? "Выборка Б · 995 проектов" : "Sample B · 995 projects"}</h3>
      <small>{ru ? "Записи PushEvent в OSSInsight по месяцам UTC. Одни и те же проекты, созданные до 2025 года. Шкала общая для обоих лет." :
        "Monthly OSSInsight PushEvent rows in UTC for the same projects created before 2025. Both years share a scale."}</small>
      <output>{label(selected)}</output>
      {[2025, 2026].map((year, j) => (
        <div key={year} className="w26-push-year">
          <b>{year}</b>
          {checks.push.slice(j * 12, j * 12 + 12).map((count, month) => {
            const i = j * 12 + month;
            const select = () => setSelected(i);
            return (
              <button key={i} aria-label={label(i)} aria-pressed={i === selected}
                onFocus={select} onPointerEnter={select} onClick={select}>
                <i style={{ height: `${(100 * count) / max}%` }} />
                {String(month + 1).padStart(2, "0")}
              </button>
            );
          })}
        </div>
      ))}
      <figcaption>{ru ? "Январь 2025 — ноябрь 2026. Скачок записей совпадает по времени со сменой сбора. График показывает проблему сопоставимости архивов. По этим событиям нельзя судить о числе коммитов или объёме разработки." :
        "January 2025 – November 2026. The jump in records coincides with a collection change. This chart illustrates a comparability problem. These events cannot establish commit counts or changes in development volume."}</figcaption>
    </figure>
  );
}

export function PopularityCheck({ ru, report }: Props) {
  const names = ru ? ["Звёзд на форк", "Звёзд на подписчика"] : ["Stars per fork", "Stars per subscriber"];
  return (
    <details className="w26-check" open={report}>
      <summary>{ru ? "Как проверяли популярность лидеров" : "Checking the leaders’ popularity"}</summary>
      <small>{ru ? "Медианы отношений по проектам. Места взяты из выборки А, все счётчики — из отдельной проверки GitHub 14 декабря 2026 года." :
        "Medians of per-project ratios. Ranks come from sample A. All counters come from a separate GitHub check on December 14, 2026."}</small>
      <table>
        <thead><tr><th scope="col">{ru ? "Места" : "Ranks"}</th><th scope="col">1–10</th><th scope="col">11–100</th></tr></thead>
        <tbody>{checks.ratios.map(([top, control], i) => (
          <tr key={i}><th scope="row">{names[i]}</th><td>{decimal(ru, top!, 2)}</td><td>{decimal(ru, control!, 2)}</td></tr>
        ))}</tbody>
      </table>
      <small>
        {ru ? "Сравнение с 90 проектами не учитывает возраст, тематику и размер аудитории. Отношения не доказывают накрутку. Для поиска подозрительных звёзд авторы " :
          "The 90 controls differ in age, subject and audience size. Ratios cannot prove manipulation. "}
        <a href="https://arxiv.org/abs/2412.13459" target="_blank" rel="noreferrer">StarScout</a>
        {ru ? " анализировали поведение аккаунтов." : " studied account behavior to identify suspicious stars."}
      </small>
    </details>
  );
}
