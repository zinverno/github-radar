import { expect, it } from "vitest";
import comparison from "./comparison.json";
import records from "./records.json";
import ids from "./ids.json";
import examples from "./examples.json";
import { normalize } from "./personal/overlap";

type Row = (typeof records)[number];
type Field = "raw" | "normalized" | "language";
function tally(rows: Row[], field: Field) {
  const count = new Map<string, number>();
  for (const r of rows) {
    const words = field === "language" ? [r.language] : r.tags.split(" ").filter(Boolean);
    const terms = new Set(field === "normalized" ? words.map(normalize) : words);
    for (const term of terms) count.set(term, (count.get(term) ?? 0) + 1);
  }
  return [...count].sort(([a, x], [b, y]) => y - x || (a < b ? -1 : 1));
}

it.each(["all", "filtered"] as const)(
  "recounts %s in the original rank positions with competition ties",
  (scope) => {
    const view = comparison[scope];
    const rows = records.filter((r) => scope === "all" || r.ai !== "AI");
    expect(rows.length).toBe(view.n);
    expect(view.groups.slice(4).reduce((n, g) => n + g.n, 0)).toBe(rows.length);
    expect(view.leaders.map((r) => r.rank)).toEqual(rows.filter((r) => r.rank <= 10).map((r) => r.rank));
    expect(view.groups[3]).toMatchObject({
      unknown: 839,
      ambiguous: 173,
      other: 265,
      ai: scope === "all" ? 750 : 0,
    });
    for (const group of view.groups) {
      const members = rows.filter((r) => r.rank >= group.start && r.rank <= group.end);
      const baseline = group.start === 1 && group.end === 2027 ? rows.filter((r) => r.rank <= 100) : rows;
      expect(group.refN).toBe(baseline.length);
      expect(group.n).toBe(members.length);
      expect(group.untagged).toBe(members.filter((r) => !r.tags).length);
      expect(group.stars).toBe(members.reduce((n, r) => n + r.stars, 0));
      expect(group.ai + group.ambiguous + group.unknown + group.other).toBe(members.length);
      for (const field of ["raw", "normalized", "language"] as const) {
        const current = tally(members, field),
          ref = tally(baseline, field);
        const expected = current.slice(0, 5).map(([name, n]) => {
          const base = ref.find(([t]) => t === name)?.[1] ?? 0;
          return {
            name,
            n,
            rank: current.findIndex(([, v]) => v === n) + 1,
            base,
            before: base ? ref.findIndex(([, v]) => v === base) + 1 : null,
          };
        });
        expect(group[field]).toEqual(expected);
      }
      if (group.merged) {
        const tag = group.merged.name;
        expect(group.merged.raw).toBe(members.filter((r) => r.tags.split(" ").includes(tag)).length);
        expect(group.merged.normalized).toBe(
          members.filter((r) => r.tags.split(" ").map(normalize).includes(tag)).length,
        );
      }
    }
  },
);

it.each(["all", "filtered"] as const)(
  "verifies %s concentration by trapezoids and exact pair supports",
  (scope) => {
    const view = comparison[scope];
    const rows = records.filter((r) => scope === "all" || r.ai !== "AI");
    const total = rows.reduce((s, r) => s + r.stars, 0);
    let area = 0,
      sum = 0,
      hhi = 0;
    for (const r of rows.slice().reverse()) {
      area += (sum + r.stars / 2) / (rows.length * total);
      sum += r.stars;
      hhi += (r.stars / total) ** 2;
    }
    expect(sum).toBe(view.total);
    expect(view.gini).toBeCloseTo(1 - 2 * area, 10);
    expect(view.hhi).toBeCloseTo(hhi, 10);
    expect(view.curve.at(-1)).toEqual({ x: 1, y: 1 });
    expect(view.created.reduce((a, b) => a + b)).toBe(view.n);
    for (const p of view.pairs) {
      const a = rows.filter((r) => r.tags.split(" ").includes(p.a));
      const b = rows.filter((r) => r.tags.split(" ").includes(p.b));
      expect([p.na, p.nb, p.joint]).toEqual([a.length, b.length, a.filter((x) => b.includes(x)).length]);
      if (a.length && b.length) expect(p.lift).toBeCloseTo((p.joint * rows.length) / (a.length * b.length), 8);
      else expect(p.lift).toBeNull();
    }
  },
);

it("binds field notes to pinned project files and IDs in R10", () => {
  const withheld = [252, 412, 585, 855, 1223, 1385, 1601];
  expect(ids).toHaveLength(2027);
  expect(ids.flatMap((id, i) => id === null ? [i + 1] : [])).toEqual(withheld);
  expect(records.filter(r => !r.name).map(r => r.rank)).toEqual(withheld);
  expect(new Set(ids.filter(id => id !== null && id > 0)).size).toBe(2027 - withheld.length);
  for (const r of examples) {
    expect(records[r.rank - 1]).toMatchObject({ name: r.name, stars: r.stars });
    expect(ids[r.rank - 1]).toBe(r.id);
    expect(r.source.startsWith("https://github.com/" + r.name + "/blob/")).toBe(true);
    expect(r.source).toMatch(/\/blob\/[0-9a-f]{40}\//);
  }
});
