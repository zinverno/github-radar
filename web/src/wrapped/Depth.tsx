import { NumberRoll } from "./NumberRoll";
import { useRanks } from "./motion";
import { useState } from "react";
import type { Selection } from "./IndexList";
import comparison from "./comparison.json";
import taxonomy from "./taxonomy.json";
import { ReadmeCheck, TagCheck } from "./Research";

type Props = { ru: boolean; filtered: boolean; inspect: (s: Selection) => void; toggle: React.ReactNode; report: boolean };
const fields = ["raw", "normalized", "language"] as const;

export function Depth({ ru, filtered, inspect, toggle, report }: Props) {
  const [bands, setBands] = useState(false);
  const [index, setIndex] = useState(0);
  const [field, setField] = useState<(typeof fields)[number]>("raw");
  const source = filtered ? comparison.filtered : comparison.all;
  const groups = source.groups.slice(bands ? 4 : 0, bands ? 8 : 4);
  const g = groups[index]!;
  const base = g.end - g.start + 1;
  const num = (n: number) => n.toLocaleString(ru ? "ru" : "en");
  const ranks = useRanks(g[field], ru);
  const pct = (filtered ? g.n / base : g.ai / g.n) * 100;
  const entries = [
    ["AI", ru ? "Явные метки ИИ" : "Explicit AI tags", g.ai],
    ["ambiguous", ru ? "Неоднозначные" : "Ambiguous", g.ambiguous],
    ["other", ru ? "Другие области" : "Other fields", g.other],
    ["unknown", ru ? "Не определено" : "Unknown", g.unknown],
  ] as const;
  const scope = { start: g.start, depth: g.end };
  return (
    <>
      <div>
        <div className="w26-label">
          <span />
          {ru ? "Выборка А · Глубина рейтинга" : "Sample A · Ranking depth"}
        </div>
        <h2>
          {filtered ? (ru ? "Что осталось?" : "What remains?") : ru ? "Сколько здесь ИИ?" : "How much is AI?"}
        </h2>
        <div className="w26-options">
          <button aria-pressed={!bands} onClick={() => setBands(false)}>
            {ru ? "Вложенные топы" : "Nested tops"}
          </button>
          <button aria-pressed={bands} onClick={() => setBands(true)}>
            {ru ? "Без пересечений" : "Disjoint bands"}
          </button>
        </div>
        <div className="w26-options">
          {groups.map((item, i) => (
            <button key={i} aria-pressed={i === index} onClick={() => setIndex(i)}>
              {bands ? item.start + "–" + item.end : "Top " + item.end}
            </button>
          ))}
        </div>
        <NumberRoll value={pct} ru={ru} decimals={1} suffix="%" />
        <p>
          {filtered
            ? ru
              ? `В этом диапазоне осталось ${num(g.n)} из ${num(base)}. Новые проекты на освободившиеся места не добавляем.`
              : `${num(g.n)} of ${num(base)} remain in these original positions. No replacements.`
            : ru
              ? `У ${num(g.ai)} из ${num(g.n)} проектов есть явная метка ИИ. По тегам нельзя судить, кто написал код.`
              : `${num(g.ai)} out of ${num(g.n)} have an explicit AI tag. Tags cannot tell us who wrote the code.`}
        </p>
        {toggle}
        <button className="w26-text" onClick={() => inspect(scope)}>
          {ru ? "Состав группы" : "Inspect group"} ↗
        </button>
        <ReadmeCheck ru={ru} report={report} />
        <details>
          <summary>{ru ? "Где заканчиваются данные" : "What tags cannot tell us"}</summary>
          <small>
            {ru
              ? `Без категории — ${num(g.unknown)} из ${num(g.n)}. У ${num(g.untagged)} из них вообще нет тегов, остальные не совпали со словарём. Отсутствие явной метки не исключает ИИ.`
              : `${num(g.unknown)} of ${num(g.n)} are unclassified. Of those, ${num(g.untagged)} have no tags and the rest lack a dictionary match. Missing an explicit tag does not rule out AI.`}
          </small>
          <small>
            {ru ? "Приоритет меток" : "Tag priority"} · {entries.map(([, text]) => text).join(" → ")}
          </small>
          <small>
            {entries[0][1]} · {taxonomy.categories.AI.split(" ").join(", ")}
          </small>
          <small>
            {entries[1][1]} · {taxonomy.ambiguous.split(" ").join(", ")}
          </small>
        </details>
      </div>
      <div>
        <div className="w26-stack">
          {entries.map(([key, , count], index) => {
            const start = entries.slice(0, index).reduce((sum, entry) => sum + entry[2], 0);
            return <i key={key} style={{ transform: `translateX(${100 * start / g.n}%) scaleX(${count/g.n})` }} />;
          })}
        </div>
        <div className="w26-legend">
          {entries.map(([key, text, count]) => (
            <button key={key} disabled={!count} onClick={() => inspect({ ...scope, ai: key, title: text })}>
              <i />
              {text}
              <b>{num(count)}</b>
            </button>
          ))}
        </div>
        <div className="w26-options">
          {fields.map((key, i) => (
            <button key={key} aria-pressed={field === key} onClick={() => setField(key)}>
              {(ru ? ["Теги", "Словарь R10", "Языки"] : ["Raw tags", "R10 aliases", "Languages"])[i]}
            </button>
          ))}
        </div>
        <small>
          {ru ? "Место и число проектов · полоса по доле" : "Rank and project count · bars show share"} · {ru ? "группа" : "group"} /{" "}
          {g.refN === source.n ? (ru ? "все" : "all") : "Top 100"}
        </small>
        <div className="w26-ranks" ref={ranks}>
          <small>{ru ? "По частоте" : "Frequency"}</small>
          <small>n = {num(g.n)}</small>
          <small>n = {num(g.refN)}</small>
          {g[field].map((row) => (
            <button key={row.name} data-row={row.name} onClick={() => inspect({ ...scope, field, term: row.name })}>
              <i className="w26-meter" style={{transform: `scaleX(${row.n / g.n})`}} />
              <strong>{ru && row.name === "Unknown" ? "Не указан" : row.name}</strong>
              <b>
                #{row.rank} · {num(row.n)}
              </b>
              <span>{row.before ? "#" + row.before + " · " + num(row.base) : "— · 0"}</span>
            </button>
          ))}
        </div>
        {!g[field].length && <p>{ru ? "В этой группе нет тегов." : "No tags in this group."}</p>}
        <small>
          {ru
            ? "Это срезы одного рейтинга. Равная частота даёт одно место."
            : "One snapshot, different groups. Equal counts share a rank."}
        </small>
        {(report || field !== "language") && <TagCheck ru={ru} report={report} />}
        {field === "normalized" &&
          (g.merged ? (
            <button className="w26-text" onClick={() => inspect({ ...scope, field, term: g.merged!.name })}>
              {g.merged.name} · {ru ? "исходный тег" : "raw"} {g.merged.raw} → {ru ? "по словарю" : "merged"}{" "}
              {g.merged.normalized} / {num(g.n)} ↗
            </button>
          ) : (
            <small>{ru ? "Словарь не меняет частоты этой группы." : "Aliases leave this group unchanged."}</small>
          ))}
        {field === "normalized" && (
          <details>
            <summary>{ru ? "Какие метки объединены" : "Merged tags"}</summary>
            <small>
              {ru
                ? "Каждый тег учитываем один раз на проект. Пример выбран по наибольшей прибавке."
                : "Count each tag once per project. Example chosen by largest count increase."}
            </small>
            <small>
              {Object.entries(taxonomy.aliases)
                .map(([k, v]) => k + " → " + v)
                .join(" · ")}
            </small>
          </details>
        )}
      </div>
    </>
  );
}
