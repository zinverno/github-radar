import records from "../records.json";
import ids from "../ids.json";
import taxonomy from "../taxonomy.json";
import type { Profile } from "./metrics";

const aliases: Record<string, string> = taxonomy.aliases;
export const normalize = (t: string) => (Object.hasOwn(aliases, t) ? aliases[t]! : t);
const dictionary = Object.entries(taxonomy.categories).map(([name, value]) => ({ name, tags: value.split(" ") }));
const ranking = records.map((r, i) => ({
  id: ids[i]!,
  name: r.name,
  rank: r.rank,
  language: r.language,
  tags: [...new Set(r.tags.split(" ").filter(Boolean).map(normalize))],
}));

export function overlap(p: Profile) {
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
  const suggestions = ranking
    .flatMap((r) => {
      if (visible.has(r.id)) return [];
      const common = r.tags.filter((t) => tags.has(t));
      return common.length ? [{ ...r, common, languageMatch: langs.has(r.language) }] : [];
    })
    .sort(
      (a, b) =>
        b.common.length - a.common.length || Number(b.languageMatch) - Number(a.languageMatch) || a.rank - b.rank,
    )
    .slice(0, 5);
  return { projects, exact, directions, suggestions };
}
