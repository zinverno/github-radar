import { analyze, indicators, type Facts, type Profile, type WindowStats } from "./metrics";

type Check = {
  checked: boolean;
  repositories?: boolean;
  issues: string[];
  recovered: number;
  truncated: number;
  // Counts agreed across both reads even when the calendars disagreed.
  confirmed?: Pick<WindowStats, "commits" | "pulls" | "issues" | "restricted" | "totalRepos">;
};

export type Reading = Profile & { verification?: Check };

export function assess(p: Reading): Facts {
  const f = analyze(p);
  if (p.synthetic || p.verification?.checked) return f;
  const neutral = { ...f, kind: null, secondary: null };
  return p.verification?.repositories ? neutral : { ...neutral, leader: undefined, complete: false };
}

export function highlights(p: Reading, f: Facts, ru: boolean): [string, number][] {
  if (f.kind || p.synthetic) return indicators(f, ru);
  if (!p.verification || (p.problem && !p.current)) return [];
  if (f.current)
    return [
      [ru ? "Календарь" : "Contributions", f.current.total],
      [ru ? "Активные дни" : "Active days", f.current.active],
      [ru ? "Серия, дней" : "Streak, days", f.current.longest],
    ];
  const c = p.current ?? p.verification.confirmed;
  return c && c.commits != null && c.pulls != null && c.issues != null
    ? [
        [ru ? "Коммиты" : "Commits", c.commits],
        ["Pull requests", c.pulls],
        ["Issues", c.issues],
      ]
    : [];
}
