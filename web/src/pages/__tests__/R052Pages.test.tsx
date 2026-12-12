import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, useLocation } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import { EcosystemPage } from "../EcosystemPage";
import { ExplorePage } from "../ExplorePage";
import { TopicsPage } from "../TopicsPage";

afterEach(() => vi.unstubAllGlobals());

function json(data: unknown) {
  return new Response(JSON.stringify(data));
}

const report = {
  node_counts: { developers: 0, repositories: 1, topics: 1 },
  component_count: 1,
  top_developer_centrality: [],
};

it("stages direct graph loading and never reports missing edges as an empty graph", async () => {
  let finish!: () => void;
  const pending = new Promise<void>((resolve) => { finish = resolve; });
  let fail = true;
  const fetcher = vi.fn(async (url: string) => {
    if (url.includes("/nodes")) {
      return json({ total: 2, items: [
        { node_type: "REPOSITORY", node_id: 1, label: "org/example", degree: 1, weighted_degree: 1 },
        { node_type: "TOPIC", node_id: 2, label: "test", degree: 1, weighted_degree: 1 },
      ] });
    }
    if (url.includes("/edges")) {
      if (fail) return new Response("Service Unavailable", { status: 503 });
      return json({ total: 1, items: [
        { source: ["REPOSITORY", 1], target: ["TOPIC", 2], edge_type: "tagged_with" },
      ] });
    }
    await pending;
    return json(report);
  });
  vi.stubGlobal("fetch", fetcher);
  render(<MemoryRouter><EcosystemPage /></MemoryRouter>);
  expect(fetcher.mock.calls.map(([url]) => url)).toEqual(["/api/v1/ecosystem?window=7d"]);
  finish();
  expect(await screen.findByRole("alert")).toHaveTextContent("HTTP 503");
  expect(screen.queryByText(/0 of 0 edges|graph is empty/i)).not.toBeInTheDocument();
  fail = false;
  fireEvent.click(screen.getByRole("button", { name: "Retry" }));
  expect(await screen.findByText(/1 of 1 edges/)).toBeInTheDocument();
});

function Query() {
  return <output>{useLocation().search}</output>;
}

it("pages through a partial last page and preserves unrelated URL parameters", async () => {
  const topics = Array.from({ length: 83 }, (_, n) => ({ name: `topic-${n}`, repository_count: 1 }));
  const fetcher = vi.fn(async (url: string) => {
    const params = new URL(url, "http://localhost").searchParams;
    const offset = Number(params.get("offset"));
    const limit = Number(params.get("limit"));
    return json({ items: topics.slice(offset, offset + limit), offset, limit, total: topics.length });
  });
  vi.stubGlobal("fetch", fetcher);
  render(<MemoryRouter initialEntries={["/topics?view=all&offset=40"]}><TopicsPage /><Query /></MemoryRouter>);
  await screen.findByText("41–80 of 83");
  fireEvent.click(screen.getByRole("button", { name: /Next/ }));
  await screen.findByText("81–83 of 83");
  expect(screen.getByText("?view=all&offset=80")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: /Next/ })).toBeDisabled();
  expect(screen.getByText("topic-82")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: /Previous/ }));
  await screen.findByText("topic-40");
  fireEvent.click(screen.getByRole("button", { name: /Previous/ }));
  await screen.findByText("topic-0");
  expect(screen.getByRole("button", { name: /Previous/ })).toBeDisabled();
  expect(screen.getByText("?view=all")).toBeInTheDocument();
  expect(fetcher.mock.calls.map(([url]) => url)).toEqual(
    [40, 80, 40, 0].map(offset => `/api/v1/topics?limit=40&offset=${offset}`),
  );
});

it.each([0, 87])("keeps the correct Explore state for %i repositories without a fixed test label", async total => {
  vi.stubGlobal("fetch", async () => json({
    tracked_repositories: total, repositories_with_momentum: 0, repositories: [], topics: [],
    freshness: { observed_at: "2026-01-01T00:00:00Z", stale_days: 0 },
    reference_time: "2026-01-01T00:00:00Z", window_days: 7,
    ecosystem: { developers: 0, topics: 0, edges: { owns: 0, contributes_to: 0, tagged_with: 0 } },
    developers: { emerging: [], emerging_count: 0 },
  }));
  render(<MemoryRouter><ExplorePage /></MemoryRouter>);
  await screen.findByText(total ? /87 tracked, but none/ : /No tracked repositories yet/);
  expect(screen.getByText(/7d window/)).toBeInTheDocument();
  expect(screen.queryByText(/R03-VISUAL-TEST/)).not.toBeInTheDocument();
});

it("recovers from a bookmarked offset past the last topic", async () => {
  vi.stubGlobal("fetch", async (url: string) => {
    const offset = Number(new URL(url, "http://localhost").searchParams.get("offset"));
    return json({
      offset, total: 1, limit: 40,
      items: offset ? [] : [{ name: "only-topic", repository_count: 1 }],
    });
  });
  render(<MemoryRouter initialEntries={["/topics?offset=400"]}><TopicsPage /></MemoryRouter>);
  fireEvent.click(await screen.findByRole("button", { name: /first page/ }));
  expect(await screen.findByText("only-topic")).toBeInTheDocument();
});

it("shows the empty graph message only for a successful empty result", async () => {
  vi.stubGlobal("fetch", async (url: string) => json(url.includes("window=")
    ? { ...report, node_counts: { developers: 0, repositories: 0, topics: 0 }, component_count: 0 }
    : { items: [], total: 0 }));
  render(<MemoryRouter><EcosystemPage /></MemoryRouter>);
  expect(await screen.findByText(/graph is empty/i)).toBeInTheDocument();
  expect(screen.queryByRole("alert")).not.toBeInTheDocument();
});
