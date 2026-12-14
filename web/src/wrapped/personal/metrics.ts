export type Repo = {
  id: number;
  name: string;
  tags: string[];
  language: string | null;
  moreTags: boolean;
  commits: number | null;
};
export type WindowStats = {
  commits: number | null;
  pulls: number | null;
  reviews: number | null;
  issues: number | null;
  restricted: number | null;
  totalRepos: number | null;
  days: (number | null)[];
};
export type Profile = {
  login: string;
  createdAt: string | null;
  fetchedAt: string;
  synthetic: boolean;
  problem: string | null;
  current: WindowStats | null;
  previous: WindowStats | null;
  projects: Repo[] | null;
  owned: Repo[] | null;
  ownedTotal: number | null;
  moreOwned: boolean | null;
};

export const loginPattern = /^[a-zA-Z0-9](?:[a-zA-Z0-9]|-(?=[a-zA-Z0-9])){0,38}$/;
const dayMs = 86400000;
export const span = 346;
const valid = (value: unknown): value is number => Number.isSafeInteger(value) && Number(value) >= 0;

function calendar(stats: WindowStats | null, created: string | null, year: number) {
  const start = Date.UTC(year, 0, 1);
  if (!stats || !created || stats.days.length !== span) return null;
  const offset = Math.max(0, Math.floor((Date.parse(created) - start) / dayMs));
  if (!Number.isFinite(offset) || offset >= span) return null;
  const months = Array<number>(12).fill(0);
  let total = 0,
    active = 0,
    streak = 0,
    longest = 0;
  for (let i = offset; i < span; i++) {
    const count = stats.days[i];
    if (!valid(count)) return null;
    const month = new Date(start + i * dayMs).getUTCMonth();
    months[month] = months[month]! + count;
    total += count;
    if (count) {
      active++;
      streak++;
    } else streak = 0;
    longest = Math.max(longest, streak);
  }
  const peak = Math.max(...months);
  return { total, active, longest, months, peak, best: peak ? months.indexOf(peak) : null, offset };
}

export const types = ["builder", "connector", "keeper", "explorer", "specialist", "new-wave"] as const;
export type Kind = (typeof types)[number];
export const names = {
  builder: "Builder",
  connector: "Connector",
  keeper: "Keeper",
  explorer: "Explorer",
  specialist: "Specialist",
  "new-wave": "New Wave",
};

export function analyze(p: Profile) {
  const current = calendar(p.current, p.createdAt, 2026);
  const previous = calendar(p.previous, p.createdAt, 2025);
  const comparable = current?.offset === 0 && previous?.offset === 0;
  const delta = comparable ? current.total - previous.total : null;
  const percent = delta !== null && previous?.total ? (100 * delta) / previous.total : null;
  const rows = (p.projects ?? []).slice().sort((a, b) => (b.commits ?? 0) - (a.commits ?? 0) || a.id - b.id);
  const stats = p.current;
  const actions =
    stats && valid(stats.commits) && valid(stats.pulls) && valid(stats.reviews) && valid(stats.issues)
      ? stats.commits + stats.pulls + stats.reviews + stats.issues
      : null;
  const complete =
    !!stats &&
    p.projects !== null &&
    stats.totalRepos === rows.length &&
    new Set(rows.map((r) => r.id)).size === rows.length &&
    rows.every((r) => valid(r.commits) && r.commits > 0) &&
    rows.reduce((sum, r) => sum + r.commits!, 0) === stats.commits;
  const leader = complete ? rows[0] : undefined;
  const tie = !!leader && leader.commits === rows[1]?.commits;
  const counts = new Map<string, number>();
  for (const r of rows) if (r.language) counts.set(r.language, (counts.get(r.language) ?? 0) + 1);
  const languages = [...counts].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0], "en"));
  const missing = rows.filter((r) => !r.language).length;

  // Ordered rules, frozen in docs/wrapped-personal-v1.ru.md. Never use the supplied login.
  const matches: Kind[] = [];
  if (stats && current && current.active >= 12 && complete && !missing && actions !== null && actions >= 20) {
    if (p.createdAt?.startsWith("2026-")) matches.push("new-wave");
    if (stats.reviews! >= 10 && stats.reviews! * 100 >= actions * 30) matches.push("keeper");
    const opened = stats.pulls! + stats.issues!;
    if (opened >= 12 && opened * 100 >= actions * 35) matches.push("connector");
    if (rows.length >= 4 && languages.length >= 3) matches.push("explorer");
    if (rows.length >= 2 && leader && leader.commits! * 100 >= stats.commits! * 80) matches.push("specialist");
    if (stats.commits! * 100 >= actions * 60) matches.push("builder");
  }
  return {
    kind: matches[0] ?? null,
    secondary: matches[1] ?? null,
    current,
    previous,
    delta,
    percent,
    actions,
    complete,
    leader,
    tie,
    languages,
    missing,
    rows,
    stats,
  };
}

export type Facts = ReturnType<typeof analyze>;
type RequiredStats = { [K in keyof WindowStats]: NonNullable<WindowStats[K]> };
export function indicators(f: Facts, ru: boolean): [string, number][] {
  if (!f.kind) return [];
  const s = f.stats as RequiredStats;
  const active: [string, number] = [ru ? "Дни активности" : "Active days", f.current!.active];
  const actions: [string, number] = [ru ? "Публичные действия" : "Public actions", f.actions!];
  const commits: [string, number] = [ru ? "Коммиты" : "Commits", s.commits];
  const repos: [string, number] = [ru ? "Репозитории" : "Repositories", f.rows.length];
  switch (f.kind) {
    case "new-wave":
      return [[ru ? "Дни с регистрации" : "Days since joining", span - f.current!.offset], active, actions];
    case "keeper":
      return [[ru ? "Ревью" : "Reviews", s.reviews], actions, active];
    case "connector":
      return [["Pull requests", s.pulls], ["Issues", s.issues], actions];
    case "explorer":
      return [repos, [ru ? "Разные языки" : "Languages", f.languages.length], active];
    case "specialist":
      return [[ru ? "В главном проекте" : "In top repo", f.leader!.commits!], commits, repos];
    case "builder":
      return [commits, actions, active];
  }
}

export function explanation(f: Facts, ru: boolean) {
  const s = f.stats as RequiredStats | null;
  if (!s || !f.current || !f.complete || f.missing)
    return ru
      ? "Для вывода нужны полный календарь, разбивка действий, все проекты с коммитами и их языки."
      : "A full calendar, action counts, all commit repositories and their languages are required.";
  const n = f.actions;
  switch (f.kind) {
    case "new-wave":
      return ru
        ? "Аккаунт появился в 2026 году. Видно уже не меньше 12 активных дней и 20 публичных действий."
        : "This account opened in 2026 and already shows at least 12 active days and 20 public actions.";
    case "keeper":
      return ru
        ? `Ревью составили ${s.reviews} из ${n} действий. Для Keeper нужно от 10 ревью и доля от 30%.`
        : `Reviews account for ${s.reviews} of ${n} actions. Keeper requires at least 10 reviews and a 30% share.`;
    case "connector":
      return ru
        ? `PR и issues составили ${s.pulls + s.issues} из ${n} действий. Порог — 12 таких действий и 35%.`
        : `PRs and issues account for ${s.pulls + s.issues} of ${n} actions. The thresholds are 12 and 35%.`;
    case "explorer":
      return ru
        ? `У ${f.rows.length} проектов с коммитами ${f.languages.length} разных основных языков. Порог — 4 проекта и 3 языка.`
        : `${f.rows.length} repositories with commits span ${f.languages.length} primary languages. Minimums are 4 and 3.`;
    case "specialist":
      return ru
        ? `На ${f.leader!.name} приходится ${f.leader!.commits} из ${s.commits} коммитов. Порог — 80% при двух и более проектах.`
        : `${f.leader!.name} accounts for ${f.leader!.commits} of ${s.commits} commits. Threshold is 80% across at least two repositories.`;
    case "builder":
      return ru
        ? `Коммиты составили ${s.commits} из ${n} публичных действий. Порог Builder — 60%.`
        : `Commits account for ${s.commits} of ${n} public actions. The Builder threshold is 60%.`;
    default:
      return ru
        ? "Нужно хотя бы 12 активных дней, 20 публичных действий и совпадение с одним из шести правил."
        : "At least 12 active days, 20 public actions and a match with one of six rules are required.";
  }
}
