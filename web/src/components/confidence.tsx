import { useI18n } from "../lib/language";
import type { ConfidenceLevel, Window } from "../lib/types";

export function ConfidencePill({ level }: { level: ConfidenceLevel }) {
  const { t, label } = useI18n();
  return (
    <span className={`pill pill-confidence pill-${level.toLowerCase()}`} title={`${t("Confidence")}: ${label(level)}`}>
      {label(level)}
    </span>
  );
}

export function ConfidenceBar({ value, level }: { value: number; level: ConfidenceLevel }) {
  const { t, label } = useI18n();
  const pct = Math.max(0, Math.min(100, value * 100));
  return (
    <span
      className={`confidence-bar confidence-${level.toLowerCase()}`}
      role="img"
      aria-label={`${label(level)} ${t("confidence")}, ${Math.round(pct)}%`}
    >
      <span className="confidence-bar-fill" style={{ width: `${pct}%` }} />
    </span>
  );
}

export function TrendBadge({
  trend,
  explanation,
  window,
}: {
  trend: string;
  explanation?: string | null;
  window?: Window | null;
}) {
  const { t, explain, trendDisplay } = useI18n();
  return (
    <span className={`pill pill-trend pill-trend-${trend}`} title={explain(explanation) ?? trendDisplay(trend)}>
      {trendDisplay(trend)}
      {window && !window.complete ? t(" · partial") : ""}
    </span>
  );
}
