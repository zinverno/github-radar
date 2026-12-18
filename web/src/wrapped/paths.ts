import { annual } from "./annual/contents";
import { loginPattern, types } from "./personal/metrics";

export const root = "/wrapped/2026";
export const personalEntry = root + "/personal";
export const general = [
  ["start", "Обзор", "Overview", "#c3fb62"],
  ["leaders", "Проекты года", "Projects of the year", "#ffb252"],
  ["depth", "Глубина рейтинга", "Ranking depth", "#c5a5ff"],
  ["languages", "Языки и лицензии", "Languages & licenses", "#69e9d8"],
  ["pairs", "Пересечения", "Intersections", "#ff90c5"],
  ["calendar", "Календарь", "Calendar", "#ffad78"],
  ["attention", "Внимание", "Attention", "#9ebaff"],
  ["finds", "За рамками топа", "Off the charts", "#c3fb62"],
  ["share", "Итоги на память", "Take it with you", "#ff99cb"],
  ["sources", "Методика", "Method", "#b8abff"],
] as const;
export const personalChapters = [
  ["year", "Твой год в цифрах", "Your year in numbers", "#c3fb62"],
  ["compare", "Ты против себя", "You vs. you", "#ffb252"],
  ["ecosystem", "Ты и экосистема", "Your ecosystem", "#69e9d8"],
  ["archetype", "Твой архетип", "Your archetype", "#c5a5ff"],
] as const;

export function profilePath(source: "profile" | "sample", id: string, index = 0) {
  return (
    root +
    (source === "sample" ? "/demo/" : "/u/") +
    encodeURIComponent(id) +
    (index ? "/" + personalChapters[index]![0] : "")
  );
}

export function wrappedRoute({ pathname, search, hash }: { pathname: string; search: string; hash: string }, catalog = false) {
  const params = new URLSearchParams(search);
  const legacy = pathname.replace(/\/$/, "") === "/2026";
  const [first, id, chapter, extra] = pathname
    .slice(root.length + 1)
    .replace(/\/$/, "")
    .split("/");
  const mode = legacy ? params.get("mode") : first;
  const report = mode === "report";
  const personal = mode === "personal" || mode === "u" || mode === "demo";
  const key = legacy ? hash.slice(1) : (personal ? chapter : report ? id : first) || hash.slice(1);
  // The R10 chapter slugs stay addressable. New slugs have a separate namespace.
  const current = catalog && !personal && (!legacy || !search) &&
    (!key || annual.some(([slug]) => slug === key));
  const chapters = personal ? personalChapters : current ? annual : general;
  const active = Math.max(
    0,
    chapters.findIndex(([name]) => name === key),
  );
  const login = legacy ? params.get("profile") : mode === "u" ? id : null;
  const demo = legacy ? params.get("sample") : mode === "demo" ? id : null;
  const ambiguous =
    extra !== undefined || (legacy && params.getAll("profile").length + params.getAll("sample").length > 1);
  const profile = !ambiguous && personal && login && loginPattern.test(login) ? login : null;
  const sample =
    !ambiguous && personal && demo && [...types, "quiet", "zero", "partial"].includes(demo) ? demo : null;
  function path(index: number, asReport = report) {
    if (profile) return profilePath("profile", profile, index);
    if (sample) return profilePath("sample", sample, index);
    if (personal) return personalEntry;
    const prefix = root + (asReport ? "/report" : "");
    if (current) return prefix + (index ? "/" + annual[index]![0] : "");
    return prefix + (index || catalog ? "/" + general[index]![0] : "");
  }
  return { personal, report, profile, sample, chapters, active, path, current };
}
