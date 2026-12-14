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
export const valid = (value: unknown): value is number => Number.isSafeInteger(value) && Number(value) >= 0;

export function windowOffset(created: string | null, year: number) {
  if (!created) return null;
  const offset = Math.max(0, Math.floor((Date.parse(created) - Date.UTC(year, 0, 1)) / dayMs));
  return Number.isFinite(offset) && offset < span ? offset : null;
}

function calendar(stats: WindowStats | null, created: string | null, year: number) {
  const start = Date.UTC(year, 0, 1);
  if (!stats || !created || stats.days.length !== span) return null;
  const offset = windowOffset(created, year);
  if (offset === null) return null;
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

  return {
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
