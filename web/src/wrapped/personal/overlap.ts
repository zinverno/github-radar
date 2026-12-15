import examples from "../examples.json";
import study from "../study.json";
import metadata from "./reading.json";
import records from "../records.json";
import ids from "../ids.json";
import taxonomy from "../taxonomy.json";
import type { Profile } from "./metrics";

const aliases: Record<string, string> = taxonomy.aliases;
export const normalize = (t: string) => (Object.hasOwn(aliases, t) ? aliases[t]! : t);
const dictionary = Object.entries(taxonomy.categories).map(([name, value]) => ({
  name,
  tags: value.split(" "),
}));
const ranking = records.map((r, i) => ({
  id: ids[i]!,
  name: r.name,
  rank: r.rank,
  language: r.language,
  tags: [...new Set(r.tags.split(" ").filter(Boolean).map(normalize))],
}));

// Only these files were inspected in R10 / R09. reading.json is the nine-row
// github_id, language, topics projection of the frozen R09 catalog.
export const sources = [...examples, ...study.picks];
const reviewed = sources.map((pick) => {
  const row = ranking.find((r) => r.id === pick.id);
  if (row) return row;
  const r = metadata.find((r) => r.id === pick.id)!;
  return {
    id: pick.id,
    name: pick.name,
    rank: null,
    language: r.language,
    tags: [...new Set(r.tags.split(" ").map(normalize))],
  };
});
export const languageCounts = new Map<string, number>();
for (const r of ranking) languageCounts.set(r.language, (languageCounts.get(r.language) ?? 0) + 1);
export const rankingSize = ranking.length;

export function overlap(p: Profile, reviewedOnly = false) {
  const owns = new Set(p.owned?.map((r) => r.id));
  const contributed = new Set(p.projects?.map((r) => r.id));
  const visible = new Map([...(p.owned ?? []), ...(p.projects ?? [])].map((r) => [r.id, r]));
  const projects = [...visible.values()];
  const langs = new Set(projects.map((r) => r.language).filter(Boolean));
  const tags = new Set(projects.flatMap((r) => r.tags).map(normalize));
  const exact = ranking
    .filter((r) => visible.has(r.id))
    .map((r) => ({ ...r, owned: owns.has(r.id), commit: contributed.has(r.id) }));
  const directions = dictionary
    .map(({ name, tags: keys }) => ({
      name,
      common: keys.filter((t) => tags.has(t)),
      n: projects.filter((r) => r.tags.some((t) => keys.includes(normalize(t)))).length,
      total: ranking.filter((r) => r.tags.some((t) => keys.includes(t))).length,
    }))
    .filter((d) => d.n && d.total)
    .sort((a, b) => b.n - a.n || a.name.localeCompare(b.name, "en"));
  const suggestions = (reviewedOnly ? reviewed : ranking)
    .flatMap((r) => {
      if (visible.has(r.id)) return [];
      const common = r.tags.filter((t) => tags.has(t));
      const languageMatch = !!r.language && r.language !== "Unknown" && langs.has(r.language);
      return common.length || (reviewedOnly && languageMatch) ? [{ ...r, common, languageMatch }] : [];
    })
    .sort(
      (a, b) =>
        b.common.length - a.common.length ||
        Number(b.languageMatch) - Number(a.languageMatch) ||
        (a.rank ?? rankingSize + 1) - (b.rank ?? rankingSize + 1) ||
        a.id - b.id,
    )
    .slice(0, reviewedOnly ? 3 : 5);
  return { projects, exact, directions, suggestions };
}

export type Member = [number, number | null, number | null];

export function matchIds(p: Profile, members: Member[]) {
  const local = new Set([...(p.owned ?? []), ...(p.projects ?? [])].map((r) => r.id));
  const hits = members.filter(([id]) => local.has(id));
  return {
    a: hits.filter(([, a]) => a != null).length,
    b: hits.filter(([, , b]) => b != null).length,
    both: hits.filter(([, a, b]) => a != null && b != null).length,
    union: hits.length,
  };
}
