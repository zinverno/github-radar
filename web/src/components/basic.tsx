import { useI18n } from "../lib/language";
import { ApiError } from "../lib/api";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";

export function Loading({ label }: { label?: string }) {
  const { t } = useI18n();
  return (
    <div className="loading" role="status" aria-live="polite">
      <span className="skeleton" aria-hidden="true" />
      <span>{label ?? t("Loading…")}</span>
    </div>
  );
}

function russianError(error: Error) {
  if (error instanceof ApiError) {
    if (error.status === 404) return "Запись не найдена в каталоге.";
    if (error.status === 422 || error.status === 400) return "Проверьте параметры запроса.";
    if (error.status === 429) return "Слишком много запросов.";
    return `Сервер вернул код HTTP ${error.status}.`;
  }
  if (error.message.includes("graph changed")) return "Граф обновился во время загрузки. Загрузите его ещё раз.";
  if (error.message.includes("display limit")) return "Граф превышает предел отображения в 100 000 узлов или связей.";
  if (error.message.includes("Incomplete graph")) return "Граф загружен не полностью. Повторите запрос, чтобы получить все узлы и связи.";
  return "Не удалось получить ответ от сервера.";
}

export function ErrorState({
  title,
  error,
  onRetry,
}: {
  title?: string;
  error: Error;
  onRetry?: () => void;
}) {
  const { t, ru } = useI18n();
  return (
    <section className="error-state" role="alert">
      <h2>{title ?? t("Something went wrong")}</h2>
      <p>{ru ? russianError(error) : error.message}</p>
      <p className="muted">
        {error instanceof ApiError && error.status === 503 ? t("Radar is busy. Wait a moment and retry.") : t("Check the address or try again.")}
      </p>
      {onRetry ? (
        <button type="button" className="button" onClick={onRetry}>
          {t("Retry")}
        </button>
      ) : (
        <Link className="button" to="/">
          {t("Back to dashboard")}
        </Link>
      )}
    </section>
  );
}

export function EmptyState({ children }: { children: ReactNode }) {
  return (
    <div className="empty-state" role="status">
      <p>{children}</p>
    </div>
  );
}

export function Card({
  title,
  children,
  action,
  className,
}: {
  title?: ReactNode;
  children: ReactNode;
  action?: ReactNode;
  className?: string;
}) {
  return (
    <section className={`card${className ? ` ${className}` : ""}`}>
      {(title || action) && (
        <header className="card-header">
          <h2>{title}</h2>
          {action && <div className="card-action">{action}</div>}
        </header>
      )}
      <div className="card-body">{children}</div>
    </section>
  );
}