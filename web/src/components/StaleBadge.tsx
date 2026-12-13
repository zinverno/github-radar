import { useI18n } from "../lib/language";

export function StaleBadge({ days }: { days: number }) {
  const { ru, plain, word } = useI18n();
  if (days <= 0) return null;
  const age = `${plain(days)} ${word(days, "days")}`;
  return (
    <span className="tag" title={ru
      ? `Последний снимок сделан ${age} назад. Сигналы могли устареть.`
      : `Dataset last observed ${age} ago — signals may be outdated.`}>
      {ru ? `${age} назад` : `${age} stale`}
    </span>
  );
}

export function FreshnessNote({ observedAt, staleDays }: { observedAt: string; staleDays: number | null }) {
  const { ru, word, plain } = useI18n();
  if (staleDays == null || staleDays <= 0) {
    return <p className="muted">{ru ? `Данные на ${observedAt}.` : `Dataset is up to date as of ${observedAt}.`}</p>;
  }
  const age = `${plain(staleDays)} ${word(staleDays, "days")}`;
  return <p className="muted">{ru
    ? `Снимок сделан ${age} назад (${observedAt}). Сигналы могли устареть.`
    : `Dataset last updated ${age} ago (${observedAt}) — signals may be outdated.`}</p>;
}
