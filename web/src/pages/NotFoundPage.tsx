import { useI18n } from "../lib/language";
import { Link } from "react-router-dom";

export function NotFoundPage() {
  const { t } = useI18n();
  return (
    <section aria-labelledby="not-found-title">
      <h1 id="not-found-title">{t("Page not found")}</h1>
      <p className="muted">{t("The path you requested does not exist in this application.")}</p>
      <Link className="button" to="/">
        {t("Back to dashboard")}
      </Link>
    </section>
  );
}