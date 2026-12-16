import { useMemo, useState } from "react";
import { CatalogMatches } from "./CatalogMatches";
import { Mark } from "../../components/IdenticonField";
import type { Facts, Reading } from "./snapshots";
import { overlap, languageCounts, rankingSize, sources } from "./overlap";

const labels: Record<string, [string, string]> = {
  AI: ["ИИ", "AI"],
  devtools: ["Инструменты", "Dev tools"],
  systems: ["Системное ПО", "Systems"],
  web: ["Веб", "Web"],
  "mobile-desktop": ["Приложения", "Apps"],
  infra: ["Инфраструктура", "Infrastructure"],
  data: ["Данные", "Data"],
  knowledge: ["Знания", "Knowledge"],
  security: ["Безопасность", "Security"],
  creative: ["Творчество", "Creative"],
  learning: ["Обучение", "Learning"],
};

export default function Ecosystem({ p, f, ru }: { p: Reading; f: Facts; ru: boolean }) {
  const { projects, exact, directions, suggestions } = useMemo(() => overlap(p, true), [p]);
  const [language, pickLanguage] = useState<string>();
  const leaders = f.languages.slice(0, 2);
  const primary = new Intl.ListFormat(ru ? "ru" : "en").format(leaders.map(([name]) => name));
  const n = leaders.reduce((count, [, v]) => count + v, 0);
  const pct = (v: number) =>
    ((v * 100) / rankingSize).toLocaleString(ru ? "ru" : "en", { maximumFractionDigits: 1 }) + "%";
  const total = p.current?.totalRepos ?? p.verification?.confirmed?.totalRepos;
  const match = !!projects.length;
  const incomplete =
    p.moreOwned || !p.owned || !p.projects || p.projects.length !== total || projects.some((r) => r.moreTags);
  return (
    <>
      <div>
        <div className="w26-label">
          <span />
          {p.synthetic && (ru ? "Пример · " : "Demo · ")}
          {ru ? "Выборка R10" : "R10 ranking"}
        </div>
        <h2>{ru ? "Ты и экосистема" : "Your ecosystem"}</h2>
        <CatalogMatches key={p.login} p={p} ru={ru} />
        {leaders.length > 0 && (
          <>
            <p className="wp-insight">
              <strong>{primary}</strong> ·{" "}
              {ru
                ? `${n} из ${f.rows.length} видимых проектов с твоими коммитами.`
                : `${n} of ${f.rows.length} visible repositories with your commits.`}
            </p>
            <div className="wp-directions">
              <small>{ru ? "Основной язык" : "Primary language"}</small>
              <small>{ru ? "Проекты" : "Projects"}</small>
              <small>R10 · n = {rankingSize.toLocaleString(ru ? "ru" : "en")}</small>
              {f.languages.slice(0, 3).map(([name, count]) => {
                const matched = languageCounts.get(name) ?? 0;
                return (
                  <button
                    key={name}
                    aria-expanded={language === name}
                    onClick={() => pickLanguage(name === language ? undefined : name)}
                  >
                    <b className="wp-field">
                      {language === name ? "−" : "+"} {name}
                    </b>
                    <span>
                      {count} / {f.rows.length}
                    </span>
                    <span>
                      {matched} · {pct(matched)}
                    </span>
                  </button>
                );
              })}
            </div>
            {language && (
              <div className="wp-matches">
                {f.rows
                  .filter((r) => r.language === language)
                  .map((r) => (
                    <small key={r.id}>
                      {r.name} · {r.commits ?? "—"} {ru ? "коммитов" : "commits"}
                    </small>
                  ))}
              </div>
            )}
            <small>
              {ru
                ? "Язык относится к проекту. Долю написанного кода по нему не измерить."
                : "Project languages do not measure the share of code you wrote."}
            </small>
          </>
        )}
        <p className="wp-match">
          {!match
            ? ru
              ? "Нет списка проектов."
              : "The project list is unavailable."
            : ru
              ? `Совпадения ID с рейтингом из 2 027 проектов — ${exact.length} из ${projects.length} видимых проектов.`
              : `${exact.length} of ${projects.length} visible projects match an ID in the 2,027 ranked repositories.`}
        </p>
        {exact.map((r) => (
          <a
            key={r.id}
            className="w26-text"
            href={"https://github.com/" + r.name}
            target="_blank"
            rel="noreferrer"
          >
            #{r.rank} {r.name}
            {r.owned && (ru ? " · свой" : " · owned")}
            {r.commit && (ru ? " · с коммитами" : " · commits")} ↗
          </a>
        ))}
        <small>
          {!p.synthetic
            ? ru
              ? "Владение проектом и вклад в него проверяются раздельно. Общие теги не доказывают сотрудничество."
              : "Ownership and commits are checked separately. Shared tags do not establish collaboration."
            : ru
              ? "Связи смоделированы. Это не сведения об авторстве или вкладе владельца имени."
              : "Simulated matches only. No authorship or contribution by this username is implied."}
        </small>
        {directions.length > 0 && (
          <details>
            <summary>{ru ? "Совпадения по тегам" : "Tag matches"}</summary>
            <div className="wp-directions">
              <small>{ru ? "Направление · по тегам" : "Field · by tags"}</small>
              <small>{ru ? "В выборке" : "Sample"}</small>
              <small>R10</small>
              {directions.map((d) => (
                <div key={d.name}>
                  <div className="wp-field">
                    <b>{labels[d.name]![ru ? 0 : 1]}</b>
                    <small>{d.common.join(" · ")}</small>
                  </div>
                  <span>
                    {d.n} / {projects.length}
                  </span>
                  <span>{d.total} / 2&thinsp;027</span>
                </div>
              ))}
            </div>
          </details>
        )}
        <details>
          <summary>{ru ? "Какие проекты учтены" : "Coverage & evidence"}</summary>
          <small>
            {ru ? "Свои" : "Owned"} {p.owned?.length ?? "—"} / {p.ownedTotal ?? "—"} ·{" "}
            {ru ? "С коммитами" : "With commits"} {p.projects?.length ?? "—"} / {total ?? "—"}
          </small>
          {projects.map((r) => (
            <small key={r.id}>
              {r.name} · {p.owned?.some((o) => o.id === r.id) && (ru ? "свой " : "owned ")}
              {p.projects?.some((o) => o.id === r.id) && (ru ? "коммиты " : "commits ")}· {r.language ?? "—"}{" "}
              · {r.tags.join(" · ") || "—"}
            </small>
          ))}
          <small>
            {ru
              ? `Объединение по ID. До ${p.synthetic ? 20 : 40} своих проектов. За запрос до ${p.synthetic ? 12 : 100} с коммитами и 12 меток на проект. Категории пересекаются.`
              : `Unique IDs across up to ${p.synthetic ? 20 : 40} owned repositories and ${p.synthetic ? 12 : 100} with commits per query. Up to 12 topics per project. Fields can overlap.`}
          </small>
        </details>
        {incomplete && (
          <small>{ru ? "Список или метки неполны." : "Repository or tag coverage is partial."}</small>
        )}
      </div>
      <div>
        <h3 className="wp-read">
          <Mark name="projects" size={32} />
          {ru ? "Что изучить в 2027" : "Explore in 2027"}
        </h3>
        <small>
          {ru
            ? "Из находок R09 и R10. Сначала общие теги, затем совпадение основного языка."
            : "From R09 and R10 field notes. Shared tags first, then a matching primary language."}
        </small>
        <ol className="wp-suggestions">
          {suggestions.map((r, i) => {
            const pick = sources.find((item) => item.id === r.id)!;
            return (
              <li key={r.id} style={{ animationDelay: i * 105 + "ms" }}>
                <a href={"https://github.com/" + r.name} target="_blank" rel="noreferrer">
                  <strong>{r.name} ↗</strong>
                </a>
                <small>
                  {r.rank ? "R10 #" + r.rank : "R09"} ·{" "}
                  {r.common.length > 0 && (ru ? "Теги " : "Tags ") + r.common.join(", ")}
                  {r.common.length > 0 && r.languageMatch && " · "}
                  {r.languageMatch &&
                    r.language +
                      (ru ? " как в " : " as in ") +
                      (
                        p.projects?.find((x) => x.language === r.language) ??
                        projects.find((x) => x.language === r.language)
                      )?.name}
                </small>
                <div>
                  {ru ? pick.ru : pick.en}{" "}
                  <a className="wp-code" href={pick.source} target="_blank" rel="noreferrer">
                    {ru ? "Код" : "Code"} ↗
                  </a>
                </div>
              </li>
            );
          })}
        </ol>
        {!suggestions.length && (
          <p>
            {ru
              ? "Для рекомендации не нашли совпадений по доступным тегам или языкам."
              : "No match in the available tags or languages."}
          </p>
        )}
      </div>
    </>
  );
}
