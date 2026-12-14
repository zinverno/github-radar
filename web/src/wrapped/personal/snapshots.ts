import { analyze, span, valid, windowOffset, type Kind, type Profile, type WindowStats } from "./metrics";

type Check = {
  checked: boolean;
  repositories?: boolean;
  issues: string[];
  recovered: number;
  truncated: number;
  confirmed?: Pick<WindowStats, "commits" | "pulls" | "issues" | "restricted" | "totalRepos">;
};

export type Reading = Profile & { verification?: Check };
export type Confidence = "high" | "medium" | "low" | "insufficient";
export const order: Kind[] = ["new-wave", "keeper", "connector", "explorer", "specialist", "builder"];

export function assess(p: Reading) {
  const f = analyze(p);
  const check = p.verification;
  const trusted = p.synthetic || (!!check && !(p.problem && !p.current));
  const complete = f.complete && (p.synthetic || (check?.repositories ?? check?.checked) === true);
  const leader = complete ? f.leader : undefined;
  const offset = windowOffset(p.createdAt, 2026);
  const s = f.stats ?? (trusted ? check?.confirmed : undefined);
  const measured = (n: unknown) => (valid(n) ? n : null);
  const commits = measured(s?.commits);
  const reviews = measured(f.stats?.reviews);
  const pulls = measured(s?.pulls);
  const issues = measured(s?.issues);
  const events = [commits, reviews, pulls, issues].filter(valid);
  const known = events.reduce((n, count) => n + count, 0);
  const visible = f.rows.filter((r) => valid(r.commits) && r.commits > 0);
  const distinct = new Set(f.rows.map((r) => r.id)).size === f.rows.length;
  const projects = p.projects && distinct && s ? visible.length : null;
  const languages = [...new Set(visible.flatMap((r) => (r.language ? [r.language] : [])))];
  const days =
    offset !== null && f.stats?.days.length === span ? f.stats.days.slice(offset).filter(valid).length : null;
  const coverage = {
    calendar: { seen: days, total: offset === null ? null : span - offset, full: !!f.current },
    events: { seen: s ? events.length : null, total: 4, full: f.actions !== null },
    projects: { seen: projects, total: measured(s?.totalRepos), full: complete },
    languages: {
      seen: p.projects && distinct ? f.rows.length - f.missing : null,
      total: p.projects && distinct ? f.rows.length : null,
      full: complete && !f.missing,
    },
  };
  const full = Object.values(coverage).every((c) => c.full) && (p.synthetic || check?.checked === true);
  const sustained = !!f.current && f.current.active >= 12;
  // A positive per-project count proves at least one action, even without the aggregate.
  // Never add those rows to the action total or use them as a share denominator.
  const minimum = commits === null && projects !== null ? Math.max(projects, known) : known;
  const enough = trusted && offset !== null && (minimum >= 20 || (sustained && minimum >= 10));
  const opened = pulls !== null && issues !== null ? pulls + issues : (pulls ?? issues);
  // Missing action types rule out shares. Compare only observed counts and cap the evidence at 3.
  const largest = Math.max(...[reviews, opened, commits].filter(valid));
  function activityPoints(n: number | null, minimum: number, near: number, strong: number) {
    if (n === null || n < minimum) return 0;
    if (f.actions === null) return 1 + Number(n >= minimum * 2) + Number(n === largest);
    return 1 + Number(100 * n >= near * f.actions) + 2 * Number(100 * n >= strong * f.actions);
  }
  const scores: Record<Kind, number> = {
    "new-wave": p.createdAt?.startsWith("2026-") && known >= 20 ? 2 + 2 * Number(sustained) : 0,
    keeper: activityPoints(reviews, 10, 20, 30),
    connector: activityPoints(opened, 12, 25, 35),
    explorer:
      projects !== null && projects >= 4
        ? 1 + Number(languages.length >= 2) + 2 * Number(languages.length >= 3)
        : 0,
    specialist:
      leader && f.rows.length >= 2 && commits && leader.commits
        ? 1 + Number(100 * leader.commits >= 65 * commits) + 2 * Number(100 * leader.commits >= 80 * commits)
        : 0,
    builder: activityPoints(commits, 12, 45, 60),
  };
  // Stable sort preserves the published v1 order for equal support.
  const matches = enough ? order.filter((k) => scores[k] >= 2).sort((a, b) => scores[b] - scores[a]) : [];
  const kind = matches[0] ?? null;
  const secondary = matches[1] && scores[matches[1]] === 4 ? matches[1] : null;
  let confidence: Confidence = enough ? "low" : "insufficient";
  if (kind) {
    const strong = scores[kind] === 4 && known >= 20;
    confidence =
      strong && sustained && full
        ? "high"
        : strong && (sustained || (!f.current && f.actions !== null))
          ? "medium"
          : "low";
  }
  return {
    ...f,
    complete,
    leader,
    tie: complete && f.tie,
    offset,
    known,
    enough,
    coverage,
    full,
    kind,
    secondary,
    scores,
    confidence,
    projects,
    projectLanguages: languages,
    commits,
    reviews,
    pulls,
    issues,
  };
}

export type Facts = ReturnType<typeof assess>;
export const confidenceLabels = {
  high: ["Высокая уверенность", "High confidence"],
  medium: ["Средняя уверенность", "Medium confidence"],
  low: ["Низкая уверенность", "Low confidence"],
  insufficient: ["Недостаточно данных", "Insufficient data"],
} as const;

export function highlights(p: Reading, f: Facts, ru: boolean): [string, number][] {
  if (
    !p.synthetic &&
    (!p.verification || (p.problem && !p.current) || (!p.current && !p.verification.confirmed))
  )
    return [];
  const values = {
    active: [ru ? "Активные дни" : "Active days", f.current?.active],
    actions: [ru ? "Публичные действия" : "Public actions", f.actions],
    commits: [ru ? "Коммиты" : "Commits", f.commits],
    repos: [
      f.complete ? (ru ? "Проекты" : "Repositories") : ru ? "Видно проектов" : "Visible repos",
      f.projects,
    ],
    languages: [ru ? "Языки проектов" : "Repo languages", f.projectLanguages.length || null],
    days: [ru ? "Дней с регистрации" : "Days since joining", f.offset !== null ? span - f.offset : null],
    reviews: [ru ? "Ревью" : "Reviews", f.reviews],
    pulls: ["Pull requests", f.pulls],
    issues: ["Issues", f.issues],
    leader: [ru ? "В главном проекте" : "In top repo", f.leader?.commits],
    calendar: [ru ? "Календарь" : "Contributions", f.current?.total],
    streak: [ru ? "Серия, дней" : "Streak, days", f.current?.longest],
  } as const;
  type Field = keyof typeof values;
  const primary: Record<Kind, Field[]> = {
    "new-wave": ["days", "active", "actions"],
    keeper: ["reviews", "actions", "active"],
    connector: ["pulls", "issues", "actions"],
    explorer: ["repos", "languages", "active"],
    specialist: ["leader", "commits", "repos"],
    builder: ["commits", "actions", "active"],
  };
  const fields = new Set<Field>(f.kind ? primary[f.kind] : []);
  for (const key of [
    "calendar",
    "active",
    "streak",
    "commits",
    "pulls",
    "issues",
    "reviews",
    "repos",
  ] as const)
    fields.add(key);
  const result: [string, number][] = [];
  for (const key of fields) {
    const [label, value] = values[key];
    if (valid(value)) result.push([label, value]);
    if (result.length === 3) break;
  }
  return result;
}
