import { useI18n } from "../lib/language";
export function Pager({
  offset,
  limit,
  total,
  onPage,
}: {
  offset: number;
  limit: number;
  total: number;
  onPage: (offset: number) => void;
}) {
  const { t, plain } = useI18n();
  const hasPrevious = offset > 0;
  const hasNext = offset + limit < total;
  return (
    <nav className="pager" aria-label={t("Pagination")}>
      <span className="muted">
        {total === 0 ? t("0 results") : `${plain(offset + 1)}–${plain(Math.min(offset + limit, total))} ${t("of")} ${plain(total)}`}
      </span>
      <button
        type="button"
        className="button"
        disabled={!hasPrevious}
        onClick={() => onPage(Math.max(0, offset - limit))}
      >
        {t("← Previous")}
      </button>
      <button
        type="button"
        className="button"
        disabled={!hasNext}
        onClick={() => onPage(offset + limit)}
      >
        {t("Next →")}
      </button>
    </nav>
  );
}