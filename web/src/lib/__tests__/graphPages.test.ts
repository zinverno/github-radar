import { afterEach, expect, it, vi } from "vitest";
import { graphEdges, graphNodes } from "../endpoints";

afterEach(() => vi.unstubAllGlobals());

it("loads every edge beyond the old 10,000 row cutoff", async () => {
  const fetcher = vi.fn(async (url: string) => {
    const query = new URL(url, "http://localhost").searchParams;
    expect(query.get("limit")).toBe("1000");
    const offset = Number(query.get("offset"));
    const total = 13001;
    const items = Array.from({ length: Math.min(1000, total - offset) }, (_, index) => ({
      source: ["REPOSITORY", 1], target: ["TOPIC", offset + index], edge_type: "tagged_with",
    }));
    return Response.json({ offset, total, items, revision: "a" });
  });
  vi.stubGlobal("fetch", fetcher);
  const edges = await graphEdges("a");
  expect(fetcher).toHaveBeenCalledTimes(14);
  expect(edges).toHaveLength(13001);
  expect(edges[13000]?.target.node_id).toBe(13000);
});

it.each([
  { total: 1, items: [] },
  { total: 0, items: [], revision: "b" },
  { total: 100001, items: [] },
  { total: 1, items: [{}], offset: 1 },
])("rejects partial, inconsistent or oversized projections", async page => {
  vi.stubGlobal("fetch", async () => Response.json({ revision: "a", ...page }));
  await expect(graphNodes(null, "a")).rejects.toThrow(/graph/);
});
