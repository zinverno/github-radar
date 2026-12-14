import { lazy, Suspense, useEffect, useRef, useState, type CSSProperties } from "react";
import { Link } from "react-router-dom";
import fixtures from "./fixtures.json";
import { explanation, loginPattern, names, span, types, type Facts } from "./metrics";
import { Mascot } from "./Mascot";
import { inks } from "./icons";
import { Card } from "./Card";
import { assess, highlights, type Reading } from "./snapshots";
import "./personal.css";

const Ecosystem = lazy(() => import("./Ecosystem"));
type Launch = (source: "sample" | "profile", id: string, reading?: Reading) => void;
const failure = {
  invalid: ["Проверьте имя пользователя GitHub.", "Check the GitHub username."],
  unknown: ["Публичный профиль не найден.", "Public profile not found."],
  late: ["Аккаунт создан после 12 декабря 2026 года.", "Account created after December 12, 2026."],
  busy: ["Сервис занят. Попробуйте позже.", "The service is busy. Please try later."],
  offline: [
    "Персональные итоги временно недоступны. Общие итоги и примеры открываются без них.",
    "Personal results are unavailable. The general report and examples still work.",
  ],
} as const;

function Entry({ ru, open }: { ru: boolean; open: Launch }) {
  const [search, setSearch] = useState("");
  const [sample, setSample] = useState("builder");
  const [error, setError] = useState<keyof typeof failure>();
  const [pending, setPending] = useState(false);
  const request = useRef<AbortController>();
  useEffect(() => () => request.current?.abort(), []);
  const extra = ru ? ["Мало данных", "Нулевая база", "Пропуски"] : ["Low activity", "Zero baseline", "Partial"];
  const login = search.trim().replace(/^@/, "");
  const choose = (key: string) => {
    setSearch("");
    request.current?.abort();
    request.current = undefined;
    setPending(false);
    setError(undefined);
    setSample(key);
  };
  async function submit() {
    if (request.current) return;
    if (!search.trim()) return open("sample", sample);
    if (!loginPattern.test(login)) return setError("invalid");
    const controller = new AbortController();
    request.current = controller;
    setPending(true);
    setError(undefined);
    const timeout = setTimeout(() => controller.abort(), 48000);
    try {
      const response = await fetch("/api/wrapped/personal", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ login }),
        credentials: "omit",
        cache: "no-store",
        redirect: "error",
        referrerPolicy: "no-referrer",
        signal: controller.signal,
      });
      const data = await response.json();
      if (request.current !== controller) return;
      if (!response.ok)
        return setError(
          data?.error === "missing_user"
            ? "unknown"
            : response.status === 422
              ? "late"
              : response.status === 429
                ? "busy"
                : "offline",
        );
      if (
        data?.synthetic !== false ||
        data.login?.toLowerCase() !== login.toLowerCase() ||
        !data.verification ||
        !Array.isArray(data.verification.issues) ||
        !Array.isArray(data.current?.days)
      )
        return setError("offline");
      open("profile", data.login, data);
    } catch {
      if (request.current === controller) setError("offline");
    } finally {
      clearTimeout(timeout);
      if (request.current === controller) {
        request.current = undefined;
        setPending(false);
      }
    }
  }
  return (
    <section className="w26-slide wp-entry" aria-label="Personal Wrapped">
      <div>
        <div className="w26-label">
          <span />
          Personal Wrapped · 2026
        </div>
        <h2>
          {ru ? "А каким был ваш" : "What about your"}
          <em>2026?</em>
        </h2>
        <p>
          {ru
            ? "Введите имя публичного профиля GitHub или выберите вымышленный пример."
            : "Enter a public GitHub username or choose a fictional example."}
        </p>
        <form
          aria-busy={pending}
          onSubmit={(e) => {
            e.preventDefault();
            void submit();
          }}
        >
          <label htmlFor="wp-login">{ru ? "Профиль GitHub" : "GitHub profile"}</label>
          <div className="wp-input">
            <span>@</span>
            <input
              id="wp-login"
              autoComplete="off"
              autoCapitalize="none"
              spellCheck={false}
              value={search}
              disabled={pending}
              placeholder={(ru ? "Демо · " : "Demo · ") + sample}
              aria-invalid={error === "invalid" || error === "unknown"}
              onChange={(e) => {
                setSearch(e.target.value);
                setError(undefined);
              }}
            />
            <button type="submit" className="w26-primary" disabled={pending}>
              {pending ? (ru ? "Сверяем…" : "Checking…") : ru ? "Смотреть" : "View"} <span>→</span>
            </button>
          </div>
          {error && <small role="alert">{failure[error][ru ? 0 : 1]}</small>}
        </form>
        <small aria-live="polite">
          {pending
            ? ru
              ? "Проверяем данные за два периода…"
              : "Checking two observation windows…"
            : ru
              ? "Имя отправляется в GitHub только по кнопке. Вход не нужен."
              : "Only submitted names are looked up on GitHub. No sign-in needed."}
        </small>
      </div>
      <div>
        <small className="wp-demo-label">{ru ? "Синтетические примеры" : "Synthetic examples"}</small>
        <div className="wp-gallery" role="group" aria-label={ru ? "Синтетические профили" : "Synthetic profiles"}>
          {types.map((k) => (
            <button
              key={k}
              aria-pressed={!search.trim() && sample === k}
              onClick={() => choose(k)}
              style={{ "--ink": inks[k][0] } as CSSProperties}
            >
              <Mascot kind={k} />
              {names[k]}
            </button>
          ))}
        </div>
        <div className="w26-options">
          {["quiet", "zero", "partial"].map((k, i) => (
            <button key={k} aria-pressed={!search.trim() && sample === k} onClick={() => choose(k)}>
              {extra[i]}
            </button>
          ))}
        </div>
      </div>
    </section>
  );
}

type PageProps = { p: Reading; f: Facts; ru: boolean };
const month = (i: number, ru: boolean) =>
  new Intl.DateTimeFormat(ru ? "ru" : "en", { month: "long", timeZone: "UTC" }).format(Date.UTC(2026, i, 1));
const period = (ru: boolean) => (ru ? "1 января – 12 декабря" : "Jan 1 – Dec 12");
function dateLabel(value: string | null, ru: boolean) {
  return value
    ? new Date(value).toLocaleDateString(ru ? "ru" : "en", {
        day: "numeric",
        month: "short",
        year: "numeric",
        timeZone: "UTC",
      })
    : "—";
}
function Metric({ label, value }: { label: string; value: string | number | null | undefined }) {
  return (
    <div>
      <dt>{label}</dt>
      <dd>{value ?? "—"}</dd>
    </div>
  );
}

function Year({ p, f, ru }: PageProps) {
  const { current: c, stats: s, leader } = f;
  const verified = p.verification?.confirmed;
  const breakdown = ru ? "Публичные действия" : "Public actions";
  return (
    <>
      <div>
        <div className="w26-label">
          <span />
          {period(ru)} 2026 UTC
        </div>
        <h2>{ru ? "Твой год в цифрах" : "Your year in numbers"}</h2>
        <div className="w26-big">{c?.total.toLocaleString(ru ? "ru" : "en") ?? "—"}</div>
        <small>{ru ? "События в календаре GitHub" : "GitHub calendar contributions"}</small>
        <dl className="wp-stats">
          <Metric
            label={ru ? "Активных дней" : "Active days"}
            value={c ? c.active + " / " + (span - c.offset) : null}
          />
          <Metric label={ru ? "Лучшая серия, дней" : "Longest streak, days"} value={c?.longest} />
          <Metric
            label={ru ? "Пик" : "Peak"}
            value={c && c.best !== null ? month(c.best, ru) + " · " + c.peak : null}
          />
        </dl>
        {!c && (verified || s) && (
          <p>
            {ru
              ? "Календарь не удалось подтвердить. Доступные счётчики сохранены."
              : "The calendar could not be verified. Confirmed counts are still available."}
          </p>
        )}
        {p.verification?.issues.some((code) => code.startsWith("2026_split")) && (
          <small>
            {ru
              ? "Срезы по частям расходятся. Показаны дважды проверенные значения за период целиком."
              : "Split windows differ. Values shown were confirmed twice for the full period."}
          </small>
        )}
        <details>
          <summary>
            {breakdown} · {f.actions ?? "—"}
          </summary>
          <dl className="wp-stats">
            <Metric label={ru ? "Коммиты" : "Commits"} value={s?.commits ?? verified?.commits} />
            <Metric label="PR" value={s?.pulls ?? verified?.pulls} />
            <Metric label={ru ? "Ревью" : "Reviews"} value={s?.reviews} />
            <Metric label="Issues" value={s?.issues ?? verified?.issues} />
          </dl>
          <small>
            {ru ? "Видимый счётчик закрытых событий" : "Reported restricted events"} ·{" "}
            {s?.restricted ?? verified?.restricted ?? "—"}.{" "}
            {ru
              ? "Тип неизвестен. Они могут входить в календарь, к коммитам их не прибавляем. Сумма четырёх видов действий может отличаться от календаря."
              : "Unknown type. They may appear in the calendar and are never added to commits. The four public counts can differ from the calendar."}
          </small>
        </details>
        <small>
          {ru ? "Дата регистрации" : "Joined"} · {dateLabel(p.createdAt, ru)}
        </small>
      </div>
      <div>
        {s && c && (
          <>
            <div
              className="wp-calendar"
              role="img"
              aria-label={ru ? "Дни по числу событий в 2026 году" : "Daily contributions in 2026"}
            >
              {s.days.map((n, i) => (
                <i
                  key={i}
                  title={new Date(Date.UTC(2026, 0, i + 1)).toISOString().slice(0, 10) + " · " + (n ?? "—")}
                  style={{ gridColumn: Math.floor((i + 3) / 7) + 1, gridRow: ((i + 3) % 7) + 1 }}
                  data-level={n === null ? "missing" : n === 0 ? 0 : n === 1 ? 1 : n <= 3 ? 2 : 3}
                />
              ))}
            </div>
            <small>
              {ru ? "Янв – дек · Пн сверху · событий в день" : "Jan – Dec · Mon first · contributions per day"}
            </small>
            <div className="wp-key">
              {["0", "1", "2–3", "4+"].map((x, i) => (
                <span key={x}>
                  <i data-level={i} />
                  {x}
                </span>
              ))}
              {!!c.offset && <small>{ru ? "Пусто до регистрации" : "Blank before joining"}</small>}
            </div>
          </>
        )}
        <h3>{ru ? "Главный проект" : "Top repository"}</h3>
        <p className="wp-major">
          {leader
            ? leader.name
            : f.complete
              ? ru
                ? "Нет коммитов"
                : "No commits"
              : ru
                ? "Неполная выборка"
                : "Partial coverage"}
        </p>
        {leader && (
          <small>
            {leader.commits} / {s!.commits} {ru ? "коммитов" : "commits"}
            {f.tie && (ru ? " · равенство, выбран меньший ID" : " · tied, lowest ID shown")}
          </small>
        )}
        <div className="wp-languages">
          {f.languages.slice(0, 3).map(([name, n]) => (
            <span key={name}>
              {name}{" "}
              <b>
                {n}/{f.rows.length}
              </b>
            </span>
          ))}
          {f.missing > 0 && (
            <span>
              {ru ? "Нет языка" : "Unknown"}{" "}
              <b>
                {f.missing}/{f.rows.length}
              </b>
            </span>
          )}
        </div>
        <small>
          {ru
            ? "Основные языки проектов с коммитами. Долю написанного кода по ним не измерить."
            : "Primary languages of commit repositories. These do not measure the code you wrote."}
        </small>
        <details>
          <summary>
            {ru ? "Проекты с коммитами" : "Commit repositories"} · {p.projects?.length ?? "—"}/
            {s?.totalRepos ?? verified?.totalRepos ?? "—"}
          </summary>
          {f.rows.map((r) => (
            <small key={r.id}>
              {r.name} · {r.language ?? "—"} · {r.commits ?? "—"} {ru ? "коммитов" : "commits"}
            </small>
          ))}
          <small>
            {!p.synthetic
              ? ru
                ? "До 100 проектов, до 100 дней с коммитами на проект в каждом запросе. Прочерк означает неполное покрытие."
                : "Up to 25 repositories and 100 commit days each per query. A dash indicates missing coverage."
              : ru
                ? "До 12 проектов и 100 дней с коммитами в каждом. Прочерк означает отсутствие полного счётчика."
                : "Up to 12 repositories and 100 commit days each. A dash means no complete measure."}
          </small>
          {!!p.verification?.truncated && (
            <small>
              {ru ? "Длинные ряды, восстановленные по кварталам" : "Clipped series recovered from quarters"} ·{" "}
              {p.verification.recovered} / {p.verification.truncated}
            </small>
          )}
        </details>
      </div>
    </>
  );
}

function Compare({ p, f, ru }: PageProps) {
  const { current: c, previous: b, delta, percent } = f;
  const [choice, select] = useState<number>();
  const i = choice ?? c?.best ?? 0;
  const num = (n: number) =>
    n.toLocaleString(ru ? "ru" : "en", { maximumFractionDigits: 1, signDisplay: "exceptZero" });
  const max = Math.max(1, c?.peak ?? 0, b?.peak ?? 0);
  const isNew = p.createdAt && p.createdAt.slice(0, 10) > "2025-12-12";
  const reason = isNew
    ? ru
      ? "В прошлом окне аккаунта ещё не было."
      : "The account did not exist in the earlier window."
    : c?.offset || b?.offset
      ? ru
        ? "Аккаунт существовал лишь часть периода."
        : "The account existed for only part of the window."
      : ru
        ? "Нет полного календаря за оба периода."
        : "A complete pair of calendars is unavailable.";
  const marker = (year: 2025 | 2026) => (year === 2025 ? b : c);
  const years = [2025, 2026] as const;
  return (
    <>
      <div>
        <div className="w26-label">
          <span />
          {ru ? "Два окна по 346 дней" : "Two 346-day windows"}
        </div>
        <h2>{ru ? "Ты против себя" : "You vs. you"}</h2>
        {delta === null ? (
          <p>{reason}</p>
        ) : (
          <>
            <div className="w26-big">{percent === null ? num(delta) : num(percent) + "%"}</div>
            <p>
              {ru
                ? `Разница по календарю GitHub за тот же период — ${num(delta)}.`
                : `Change in GitHub calendar contributions for the same dates is ${num(delta)}.`}
              {percent === null &&
                (ru
                  ? " В 2025 году было 0, процент не определён."
                  : " The 2025 baseline is zero, so the percentage is undefined.")}
            </p>
          </>
        )}
        <dl className="wp-stats">
          {years.map((y) => (
            <Metric key={y} label={String(y)} value={marker(y)?.total} />
          ))}
        </dl>
        {p.verification?.issues.some((code) => code.endsWith("_split_calendar")) && (
          <small>
            {ru
              ? "Сравниваем целые окна. Квартальные календари не складываются в такой же результат."
              : "Whole windows are compared. Quarterly calendars do not add up to the same result."}
          </small>
        )}
        <small>
          {period(ru)} · UTC · {ru ? "Декабрь по 12-е включительно" : "December through the 12th"}
        </small>
        <small>
          {p.synthetic
            ? ru
              ? "Получено в примере"
              : "Sample retrieved"
            : ru
              ? "Данные получены"
              : "Data retrieved"}{" "}
          · {dateLabel(p.fetchedAt, ru)} UTC
        </small>
      </div>
      <div>
        <h3>{ru ? "События по месяцам" : "Monthly contributions"}</h3>
        {delta === null ? (
          <p>
            {ru
              ? "Сравнение скрыто, чтобы не принять пропуски за нулевую активность."
              : "Missing observations are unavailable. No comparison is drawn."}
          </p>
        ) : (
          <>
            <div className="w26-months">
              {c!.months.map((n, j) => (
                <button key={j} aria-label={month(j, ru)} aria-pressed={i === j} onClick={() => select(j)}>
                  <span>
                    <i style={{ height: (100 * n) / max + "%" }} />
                    <i style={{ height: (100 * b!.months[j]!) / max + "%" }} />
                  </span>
                  {String(j + 1).padStart(2, "0")}
                </button>
              ))}
            </div>
            <div className="w26-series">
              <span>2026 · {c!.months[i]}</span>
              <span>2025 · {b!.months[i]}</span>
            </div>
            <small>
              {month(i, ru)} · {ru ? "Выберите месяц для сравнения" : "Choose a month to compare"}
            </small>
          </>
        )}
      </div>
    </>
  );
}

function Archetype({ p, f, ru }: PageProps) {
  const values = highlights(p, f, ru);
  const heading = ru ? "Архетип года" : "Developer archetype";
  return (
    <>
      <div style={{ "--accent": f.kind ? inks[f.kind][0] : "var(--sub)" } as CSSProperties}>
        <div className="w26-label">
          <span />
          {heading}
        </div>
        <h2>{f.kind ? names[f.kind] : ru ? "Недостаточно данных" : "Insufficient evidence"}</h2>
        <p>
          {!p.synthetic && !p.verification?.checked
            ? f.stats?.totalRepos != null && f.rows.length < f.stats.totalRepos
              ? ru
                ? `Получено ${f.rows.length} из ${f.stats.totalRepos} проектов с коммитами. Для выбора типа нужны все проекты и их языки.`
                : `Only ${f.rows.length} of ${f.stats.totalRepos} commit repositories are visible. Classification requires all projects and languages.`
              : ru
                ? "Не все данные прошли сверку. Показываем подтверждённые показатели без выбора типа."
                : "Some checks were inconclusive. Confirmed figures are shown without a classification."
            : explanation(f, ru)}
        </p>
        {f.secondary && (
          <details>
            <summary>
              {ru ? "Также подходит" : "Also qualifies"} · {names[f.secondary]}
            </summary>
            <small>{explanation({ ...f, kind: f.secondary }, ru)}</small>
          </details>
        )}
        {values.length > 0 && (
          <dl className="wp-stats">
            {values.map(([label, value]) => (
              <Metric key={label} label={label} value={value} />
            ))}
          </dl>
        )}
        <small>
          {ru
            ? "Это описание видимых действий за период. Оно не оценивает профессиональные навыки."
            : "A description of visible activity during this period. It says nothing about professional ability."}
        </small>
        <details>
          <summary>{ru ? "Как выбран тип" : "Decision order"}</summary>
          <small>
            {ru
              ? "От 12 активных дней и 20 действий (коммиты, PR, ревью, issues). Учитываем первое совпадение."
              : "At least 12 active days and 20 actions (commits, PRs, reviews and issues). First matching rule wins."}
          </small>
          <small>New Wave → Keeper → Connector → Explorer → Specialist → Builder</small>
        </details>
        <div className="w26-actions">
          <Link className="w26-text" to="?mode=personal">
            {ru ? "Все персонажи" : "All characters"} ↗
          </Link>
          <Link className="w26-text" to="/2026#sources">
            {ru ? "Общие итоги" : "General report"} ↗
          </Link>
        </div>
      </div>
      {values.length === 3 ? (
        <Card facts={f} profile={p} values={values} ru={ru} />
      ) : (
        <div className="wp-neutral" aria-label={heading}>
          {ru ? "Без классификации" : "Unclassified"}
        </div>
      )}
    </>
  );
}

type Props = {
  ru: boolean;
  sample?: string | null;
  profile?: string | null;
  reading?: Reading;
  index?: number;
  onLaunch?: Launch;
};
export default function Personal({ ru, sample, profile, reading, index, onLaunch }: Props) {
  if (onLaunch) return <Entry ru={ru} open={onLaunch} />;
  const p: Reading | undefined =
    profile != null
      ? sample == null && loginPattern.test(profile) && reading?.login === profile && !reading.synthetic
        ? reading
        : undefined
      : sample && Object.hasOwn(fixtures, sample)
        ? fixtures[sample as keyof typeof fixtures]
        : undefined;
  if (!p)
    return <Link to="?mode=personal">{ru ? "Нет данных. Выбрать профиль" : "No data. Choose a profile"}</Link>;
  const f = assess(p);
  return (
    <>
      <div className="wp-banner">
        <b>{p.synthetic ? (ru ? "Синтетический пример" : "Synthetic example") : "GitHub"}</b>{" "}
        <span>{p.synthetic ? p.login : "@" + p.login}</span>
        {(p.problem || !!p.verification?.issues.length) && (
          <span> · {ru ? "Есть пропуски" : "Partial coverage"}</span>
        )}
      </div>
      {index === 0 ? (
        <Year {...{ p, f, ru }} />
      ) : index === 1 ? (
        <Compare {...{ p, f, ru }} />
      ) : index === 2 ? (
        <Suspense fallback={<small>{ru ? "Выборка R10…" : "R10 ranking…"}</small>}>
          <Ecosystem p={p} ru={ru} />
        </Suspense>
      ) : (
        <Archetype {...{ p, f, ru }} />
      )}
    </>
  );
}
