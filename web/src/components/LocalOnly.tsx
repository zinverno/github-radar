import { useI18n } from "../lib/language";
import { useContext, type ReactNode } from "react";
import { DeploymentContext } from "../lib/deployment";

export function LocalOnly({ children }: { children: ReactNode }) {
  const { t } = useI18n();
  const mode = useContext(DeploymentContext);
  if (!mode) return <p>{t("Local tools are unavailable until deployment capabilities are confirmed.")}</p>;
  if (mode !== "local") return <p>{t("This installation provides read-only public intelligence. Local admin tools are unavailable.")}</p>;
  return <>{children}</>;
}
