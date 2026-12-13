/** Timestamps without an offset come from the UTC snapshot store. */
function timestamp(value: string) {
  return new Date(/(Z|[+-]\d\d:\d\d)$/.test(value) || !value.includes("T") ? value : value + "Z");
}

export function formatters(lang: "ru" | "en") {
  const locale = lang === "ru" ? "ru-RU" : "en-US";
  const number = (options?: Intl.NumberFormatOptions) => {
    const format = new Intl.NumberFormat(locale, options);
    return (n: number | null | undefined) => n == null || !Number.isFinite(n) ? "—" : format.format(n);
  };
  const date = (timeStyle?: "short" | "medium") => {
    const format = new Intl.DateTimeFormat(locale, { dateStyle: "medium", timeStyle, timeZone: "UTC" });
    return (value: string | null | undefined) => {
      if (!value) return "—";
      const parsed = timestamp(value);
      if (!Number.isFinite(parsed.getTime())) return "—";
      return format.format(parsed) + (timeStyle ? " UTC" : "");
    };
  };
  return {
    plain: number(), compact: number({ notation: "compact" }),
    signed: number({ signDisplay: "exceptZero" }),
    score: number({ minimumFractionDigits: 2, maximumFractionDigits: 2 }),
    pct: number({ style: "percent", signDisplay: "exceptZero", minimumFractionDigits: 1, maximumFractionDigits: 1 }),
    dateOnly: date(), dateTime: date("short"), preciseTime: date("medium"),
  };
}

export const { plain, compact, signed, score, pct, dateOnly, dateTime } = formatters("en");
export function relative(value: string | null | undefined): string {
  if (!value) return "—";
  const then = timestamp(value).getTime();
  if (Number.isNaN(then)) return "—";
  const seconds = Math.round((Date.now() - then) / 1000);
  if (seconds < 45) return "just now";
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.round(hours / 24);
  if (days < 30) return `${days}d ago`;
  const months = Math.round(days / 30);
  if (months < 12) return `${months}mo ago`;
  return `${Math.round(months / 12)}y ago`;
}