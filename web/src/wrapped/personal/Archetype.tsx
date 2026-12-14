import type { CSSProperties } from "react";
import { Link } from "react-router-dom";
import { personalEntry, root } from "../paths";
import { Card } from "./Card";
import { inks } from "./icons";
import { names, type Kind } from "./metrics";
import { confidenceLabels, highlights, order, type Facts, type Reading } from "./snapshots";

function signal(kind: Kind, f: Facts, ru: boolean) {
  const num = (n: number | null | undefined) => n?.toLocaleString(ru ? "ru" : "en") ?? "—";
  const form = (n: number | null, one: string, few: string, many: string) => {
    const rule = new Intl.PluralRules("ru").select(n ?? 0);
    return rule === "one" ? one : rule === "few" ? few : many;
  };
  switch (kind) {
    case "explorer": {
      const languages = new Intl.ListFormat(ru ? "ru" : "en").format(f.projectLanguages.slice(0, 3));
      return ru
        ? `Твои коммиты видны в ${num(f.projects)} ${form(f.projects, "проекте", "проектах", "проектах")}. Среди основных языков этих проектов — ${languages}.`
        : `Your commits span ${num(f.projects)} visible repositories. Their primary languages include ${languages}.`;
    }
    case "specialist":
      return ru
        ? `Больше всего коммитов в ${f.leader?.name} — ${num(f.leader?.commits)} из ${num(f.commits)}.`
        : `One project stands out. ${f.leader?.name} accounts for ${num(f.leader?.commits)} of your ${num(f.commits)} commits.`;
    case "new-wave":
      return ru
        ? `Аккаунт появился в 2026 году, а за плечами уже ${num(f.known)} ${form(f.known, "публичное действие", "публичных действия", "публичных действий")}.`
        : `You joined GitHub in 2026. We can already see ${num(f.known)} public actions since then.`;
    case "connector":
      return ru
        ? `В твоём профиле выделяются предложения к проектам. Открыто PR — ${num(f.pulls)}, issues — ${num(f.issues)}.`
        : `You put ideas forward on GitHub. Pull requests opened · ${num(f.pulls)}. Issues opened · ${num(f.issues)}.`;
    case "keeper":
      return ru
        ? `Ты помогаешь проверять изменения. За период GitHub показывает ${num(f.reviews)} ревью к pull requests.`
        : `Reviewing changes stands out in your activity, with ${num(f.reviews)} visible pull request reviews.`;
    case "builder":
      return ru
        ? `Твой след в коде — ${num(f.commits)} ${form(f.commits, "публичный коммит", "публичных коммита", "публичных коммитов")}.`
        : `You left your mark in code with ${num(f.commits)} public commits.`;
  }
}

function caveats(f: Facts, p: Reading, ru: boolean) {
  const { calendar, events, projects, languages } = f.coverage;
  const gaps = [];
  if (!calendar.full) gaps.push(ru ? "Не все дни подтверждены." : "Some dates could not be verified.");
  if (!events.full) gaps.push(ru ? "Нет полной разбивки действий." : "Some action counts are missing.");
  if (!projects.full)
    gaps.push(
      ru ? "Список проектов не удалось сверить целиком." : "The repository list could not be fully verified.",
    );
  if (languages.seen !== null && languages.seen !== languages.total)
    gaps.push(
      ru
        ? "GitHub указал основной язык не для всех проектов."
        : "Some repositories have no primary language on GitHub.",
    );
  if (p.verification?.issues.some((i) => i.startsWith("2026_split_")))
    gaps.push(
      ru ? "Подсчёт по частям расходится с итогом за период." : "Split windows differ from the full period.",
    );
  if (f.kind && f.confidence === "low" && f.current && f.current.active < 12)
    gaps.push(
      ru
        ? "Для уверенного вывода нужно хотя бы 12 активных дней."
        : "A stronger match needs at least 12 active days.",
    );
  if (f.kind && f.confidence === "low" && !gaps.length)
    gaps.push(
      ru
        ? "Для уверенного вывода нужны четыре балла и хотя бы 20 видимых действий."
        : "A stronger match needs four points and 20 visible actions.",
    );
  if (!f.full && !gaps.length)
    gaps.push(ru ? "Часть данных не прошла сверку." : "Some checks were inconclusive.");
  return gaps;
}

export function Archetype({ p, f, ru }: { p: Reading; f: Facts; ru: boolean }) {
  const values = highlights(p, f, ru);
  const k = f.kind;
  const heading = !k
    ? ru
      ? "Итоги года"
      : "Year in review"
    : f.confidence === "high"
      ? ru
        ? "Архетип года"
        : "Developer archetype"
      : ru
        ? "Предварительный архетип"
        : "Tentative archetype";
  const accent = k ? inks[k][0] : "var(--sub)";
  const confidence = confidenceLabels[f.confidence][ru ? 0 : 1];
  const gaps = caveats(f, p, ru);
  const rows = [
    [ru ? "Дни календаря" : "Calendar days", f.coverage.calendar],
    [ru ? "Виды действий" : "Action types", f.coverage.events],
    [ru ? "Проекты с коммитами" : "Commit repositories", f.coverage.projects],
    [ru ? "С известным языком" : "With a known language", f.coverage.languages],
  ] as const;
  return (
    <>
      <div className="wp-result" style={{ "--accent": accent } as CSSProperties}>
        <div className="w26-label">
          <span />
          {heading}
        </div>
        <h2>{k ? names[k] : ru ? "Твой ритм" : "Your rhythm"}</h2>
        <div className="wp-confidence" data-level={f.confidence}>
          {k && (
            <span aria-hidden="true">
              <i />
              <i />
              <i />
            </span>
          )}
          {confidence}
        </div>
        <p>
          {k
            ? signal(k, f, ru)
            : f.enough
              ? ru
                ? "Среди видимых действий нет одного ярко выраженного направления. Сохрани итоги года в цифрах."
                : "No single pattern stands out. Keep a snapshot of your year in numbers."
              : f.current && f.current.active >= 12
                ? ru
                  ? `В календаре много активности, но видимых действий мало для выбора типа. Активных дней — ${f.current.active}.`
                  : `Your calendar shows ${f.current.active} active days, but too few public actions have a known type.`
                : ru
                  ? "Для уверенного вывода мало открытых действий. Здесь только то, что удалось подтвердить."
                  : "There are too few visible actions for a reliable match. Here is what we could verify."}
        </p>
        {k && k !== "specialist" && f.leader && !!f.commits && (
          <small>
            {f.leader.name} · {f.leader.commits} / {f.commits} {ru ? "коммитов" : "commits"}
          </small>
        )}
        {f.secondary && (
          <details className="wp-second">
            <summary>
              {ru ? "Также подходит" : "Also qualifies"} · {names[f.secondary]}
            </summary>
            <small>{signal(f.secondary, f, ru)}</small>
          </details>
        )}
        <details className="wp-how">
          <summary>
            {k
              ? ru
                ? "Как определён архетип"
                : "How we matched you"
              : ru
                ? "Что удалось увидеть"
                : "What we could see"}
          </summary>
          <dl className="wp-coverage">
            {rows.map(([label, row]) => (
              <div key={label}>
                <dt>{label}</dt>
                <dd>
                  {row.total === 0 && row.seen === 0 ? (
                    ru ? (
                      "Нет проектов"
                    ) : (
                      "No repos"
                    )
                  ) : (
                    <>
                      {row.seen ?? "—"}
                      {(row.seen !== null || row.total !== null) && <span> / {row.total ?? "—"}</span>}
                    </>
                  )}
                </dd>
              </div>
            ))}
          </dl>
          <details>
            <summary>{ru ? "Как читать результат" : "Reading your result"}</summary>
            <small>
              {ru
                ? "Сравниваем частоту и долю коммитов, ревью, PR и issues, дату регистрации и распределение коммитов по проектам. Каждый тип набирает до четырёх баллов. При равенстве учитываем порядок ниже."
                : "We weigh counts and shares of commits, reviews, PRs and issues, join date and where you commit. Each type earns up to four points. Ties follow this order."}
            </small>
            <small>{order.map((type) => names[type] + " " + f.scores[type]).join(" · ")}</small>
            <small>
              {ru
                ? "Для вывода нужны 2 балла и 20 видимых действий либо 10 действий при 12 активных днях. Уверенность — эвристика по силе сигнала и полноте данных, без прогноза вероятности. Описываем активность, без оценки навыков."
                : "A match needs two points and 20 visible actions, or 10 actions with 12 active days. Confidence is a heuristic based on signal strength and coverage, not a probability. This describes activity without grading skill."}
            </small>
            <small>
              {ru
                ? "Считаем проекты с подтверждёнными коммитами. Язык относится к проекту. Доли считаем только при наличии всех четырёх счётчиков. Календарь может включать скрытые вклады."
                : "We count repositories with confirmed commits. Languages belong to repositories. Shares require all four public counts. Calendar totals may include restricted contributions."}
            </small>
          </details>
        </details>
        <small className="wp-limits">
          {gaps.length
            ? gaps.join(" ")
            : ru
              ? "Доступны все четыре группы данных."
              : "All four data sources available."}
        </small>
        <div className="w26-actions">
          <Link className="w26-text" to={personalEntry}>
            {ru ? "Все персонажи" : "All characters"} ↗
          </Link>
          <Link className="w26-text" to={root}>
            {ru ? "Общие итоги" : "Overview"} ↗
          </Link>
        </div>
      </div>
      {values.length ? (
        <Card facts={f} profile={p} values={values} ru={ru} />
      ) : (
        <Link className="wp-neutral" to={personalEntry}>
          {ru ? "Вернуться к профилям" : "Back to profiles"} ↗
        </Link>
      )}
    </>
  );
}
