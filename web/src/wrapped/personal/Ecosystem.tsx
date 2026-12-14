import { useMemo } from "react";
import type { Reading } from "./snapshots";
import { overlap } from "./overlap";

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

export default function Ecosystem({ p, ru }: { p: Reading; ru: boolean }) {
  const { projects, exact, directions, suggestions } = useMemo(() => overlap(p), [p]);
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
        <p>
          {!match
            ? ru
              ? "Нет списка проектов."
              : "The project list is unavailable."
            : ru
              ? `Совпадения ID с рейтингом из 2 027 проектов — ${exact.length} из ${projects.length} видимых проектов.`
              : `${exact.length} of ${projects.length} visible projects match an ID in the 2,027 ranked repositories.`}
        </p>
        {exact.map((r) => (
          <a key={r.id} className="w26-text" href={"https://github.com/" + r.name} target="_blank" rel="noreferrer">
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
          <div className="wp-directions">
            <small>{ru ? "Направление · по тегам" : "Field · by tags"}</small>
            <small>{ru ? "В выборке" : "Sample"}</small>
            <small>R10</small>
            {directions.slice(0, 3).map((d) => (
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
              {p.projects?.some((o) => o.id === r.id) && (ru ? "коммиты " : "commits ")}·{" "}
              {r.tags.join(" · ") || "—"}
            </small>
          ))}
          <small>
            {ru
              ? `Объединение по ID. До ${p.synthetic ? 20 : 40} своих проектов. За запрос до ${p.synthetic ? 12 : 100} с коммитами и 12 меток на проект. Категории пересекаются.`
              : `Unique IDs across up to ${p.synthetic ? 20 : 40} owned repositories and ${p.synthetic ? 12 : 100} with commits per query. Up to 12 topics per project. Fields can overlap.`}
          </small>
        </details>
        {incomplete && <small>{ru ? "Список или метки неполны." : "Repository or tag coverage is partial."}</small>}
      </div>
      <div>
        <h3>{ru ? "Что изучить" : "What to explore"}</h3>
        <small>
          {ru
            ? "Сначала больше общих меток R10, затем тот же основной язык и место в рейтинге. Это подсказки для чтения."
            : "Sorted by shared R10 tags, then a matching primary language, then R10 rank. Reading suggestions only."}
        </small>
        <ol className="wp-suggestions">
          {suggestions.map((r) => (
            <li key={r.id}>
              <a href={"https://github.com/" + r.name} target="_blank" rel="noreferrer">
                <small>#{r.rank}</small>
                <strong>{r.name} ↗</strong>
                <small>
                  {r.common.join(" · ")}
                  {r.languageMatch && " / " + r.language}
                </small>
              </a>
            </li>
          ))}
        </ol>
        {!suggestions.length && (
          <p>{ru ? "Для рекомендаций нет общих меток." : "No matching tags for recommendations."}</p>
        )}
      </div>
    </>
  );
}
