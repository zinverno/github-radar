import { useState } from "react";
import { api } from "../../lib/api";
import type { Profile } from "./metrics";

import { matchIds, type Member } from "./overlap";

export function CatalogMatches({ p, ru }: { p: Profile; ru: boolean }) {
  const [state, set] = useState<string>();
  async function load() {
    set("…");
    try {
      // Only a fixed public list is fetched. Personal IDs stay inside this tab.
      const { members, revision } = await api<{ members: Member[]; revision: string }>("/catalog/ids");
      const x = matchIds(p, members);
      set(
        "R11 · " +
          revision.slice(0, 10) +
          " · A " +
          x.a +
          " · Radar " +
          x.b +
          " · ∩ " +
          x.both +
          " · ∪ " +
          x.union,
      );
    } catch {
      set(ru ? "Срез R11 недоступен" : "R11 unavailable");
    }
  }
  return (
    <div>
      <button type="button" className="w26-mode" disabled={state === "…"} onClick={load}>
        {ru ? "Сверить видимые ID с R11" : "Match visible IDs with R11"}
      </button>
      <small aria-live="polite">{state}</small>
    </div>
  );
}
