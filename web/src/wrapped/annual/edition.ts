import { api } from "../../lib/api";
import type facts from "../../../../src/github_radar/api/routes/wrapped2026.json";

export type Edition = typeof facts;
export type EditionAccess = { facts: Edition; onUnavailable: () => void };
const revision = "bc2251c546608d9dcff9ae333c2de657e921735cf817f33041422fca14e6bc50";

export async function loadEdition(): Promise<Edition> {
  const report = await api<{ revision: string; wrapped?: Edition }>(
    "/catalog/report?wrapped=true&rev=" + revision,
    { cache: "no-store" },
  );
  if (report.revision !== revision || report.wrapped?.catalogRevision !== revision ||
      report.wrapped.finds?.length !== 5) {
    throw new Error("Wrapped edition mismatch");
  }
  return report.wrapped;
}
