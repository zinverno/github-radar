import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import { CatalogSearch } from "../../components/CatalogSearch";
import { EcoGraph } from "../../components/EcoGraph";
import { Logo } from "../../components/IdenticonField";
import { MotionProvider } from "../../components/MotionContext";
import { listRepositories } from "../../lib/endpoints";
import { indexGraph, neighborhood, nodeKey, projectNeighborhood } from "../../lib/graph";
import type { GraphEdge, GraphNode } from "../../lib/types";
import { TopicDetailPage } from "../TopicDetailPage";
import { EcosystemPage } from "../EcosystemPage";

afterEach(() => vi.unstubAllGlobals());

function Address() {
  const { pathname, search } = useLocation();
  return <output>{pathname}{search}</output>;
}

it("keeps literal search, cancels the last query and supports grouped keyboard navigation", async () => {
  const user = userEvent.setup();
  const fetcher = vi.fn<(url: string, init: RequestInit) => Promise<Response>>().mockImplementation(async () => Response.json({
    repositories: [{ full_name: "one/two" }], topics: [{ name: "tools" }], developers: [{ login: "one" }],
  }));
  vi.stubGlobal("fetch", fetcher);
  render(<MemoryRouter><CatalogSearch /><Address /></MemoryRouter>);
  await user.keyboard("{Control>}k{/Control}");
  const input = screen.getByRole("combobox");
  expect(input).toHaveFocus();
  await user.type(input, "%_");
  await screen.findByRole("option", { name: "Projects, one/two" });
  expect(fetcher.mock.calls[0]?.[0]).toBe("/api/v1/search?q=%25_&limit=8");
  expect(screen.getAllByRole("option")).toHaveLength(3);
  await user.keyboard("{Escape}");
  expect(fetcher.mock.calls[0]?.[1].signal?.aborted).toBe(true);
  expect(input).toHaveValue("");
  await user.type(input, "tools");
  await screen.findByRole("option", { name: "Topics, tools" });
  await user.keyboard("{ArrowDown}{Enter}");
  expect(screen.getByText("/topics/tools")).toBeVisible();
  expect(input).toHaveAttribute("aria-expanded", "false");
});

it("keeps the catalog search recoverable on a busy server", async () => {
  const fetcher = vi.fn().mockResolvedValueOnce(new Response("", { status: 503 }))
    .mockResolvedValueOnce(Response.json({ repositories: [], topics: [], developers: [] }));
  vi.stubGlobal("fetch", fetcher);
  render(<MemoryRouter><CatalogSearch /></MemoryRouter>);
  fireEvent.change(screen.getByRole("combobox"), { target: { value: "agent" } });
  fireEvent.click(await screen.findByRole("button", { name: "Retry" }));
  expect(await screen.findByText(/No matching results/)).toBeVisible();
  expect(fetcher).toHaveBeenCalledTimes(2);
});

it("sends both star limits with the API's actual parameter names", async () => {
  const fetcher = vi.fn<(url: string) => Promise<Response>>().mockResolvedValue(Response.json({ items: [] }));
  vi.stubGlobal("fetch", fetcher);
  await listRepositories({ minStars: 0, maxStars: 2000, sort: "forks" });
  const params = new URL(fetcher.mock.calls[0]![0], "http://localhost").searchParams;
  expect(params.get("min_stars")).toBe("0");
  expect(params.get("max_stars")).toBe("2000");
  expect(params.get("sort")).toBe("forks");
});

it("paginates shared members without additional fetches and labels an incomplete preview", async () => {
  const fetcher = vi.fn<(url: string) => Promise<Response>>().mockResolvedValue(Response.json({
    id: 8, name: "data", repository_count: 111, graph: null, aggregate: null,
    repositories: Array.from({ length: 100 }, (_, i) => ({
      id: i + 1, full_name: `org/name-${i}`, stars: i, topics: i % 2 ? ["data"] : ["data", "db"],
    })),
  }));
  vi.stubGlobal("fetch", fetcher);
  render(<MemoryRouter initialEntries={["/topics/data?shared=db"]}>
    <Routes><Route path="/topics/:name" element={<TopicDetailPage />} /></Routes><Address />
  </MemoryRouter>);
  await screen.findByText(/Preview of the first 100 of 111/);
  expect(screen.getByText("10 of 50 loaded matches")).toBeVisible();
  expect(screen.queryByText("org/name-1")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: /Next/ }));
  expect(screen.getByText("org/name-20")).toBeVisible();
  expect(screen.getByText("/topics/data?shared=db&offset=10")).toBeVisible();
  expect(fetcher.mock.calls.map(([url]) => url)).toEqual(["/api/v1/topics/data?window=7d&repo_limit=100"]);
  expect(screen.getByRole("link", { name: /Focus on map/ })).toHaveAttribute("href", "/ecosystem?focusType=TOPIC&focusId=8");
});

const hub: GraphNode = { node_type: "TOPIC", node_id: 1, label: "db", degree: 2, weighted_degree: 2 };
const dbs = Array.from({ length: 70 }, (_, i): GraphNode => ({
  ...hub, node_type: "REPOSITORY", node_id: i + 1, label: `owner/${String(i + 1).padStart(2, "0")}`,
}));
const other = { ...hub, label: "sql", node_id: 2 };
const edges: GraphEdge[] = dbs.map(source => ({ source, target: hub, edge_type: "tagged_with" }));
edges.push({ source: dbs[0]!, target: other, edge_type: "tagged_with" });
const graph = indexGraph([hub, ...dbs, other], edges);

it("bounds the visible projection, retaining every match and real path during filtering", () => {
  const one = neighborhood(graph, "TOPIC:1", 1, "");
  const all = projectNeighborhood("TOPIC:1", one, edges, 999);
  expect(one.matches).toHaveLength(70);
  expect(all.keys).toHaveLength(54);
  expect(all.edges).toHaveLength(53);
  expect(all.edges.every(e => edges.includes(e) && all.keys.includes(nodeKey(e.source)))).toBe(true);
  const two = neighborhood(graph, "TOPIC:1", 2, "TOPIC");
  expect(two.matches).toEqual(["TOPIC:2"]);
  expect(projectNeighborhood("TOPIC:1", two, edges, 12).keys).toEqual(["TOPIC:1", "REPOSITORY:1", "TOPIC:2"]);
  expect(neighborhood(indexGraph([hub, ...dbs, other], [...edges].reverse()), "TOPIC:1", 1, "").matches).toEqual(one.matches);
});

it("separates selection from focus, validates typed links, and allows a return to the hub", async () => {
  const user = userEvent.setup();
  render(<MemoryRouter initialEntries={["/ecosystem?focusType=PROJECT&focusId=1&depth=4"]}>
    <EcoGraph graph={graph} hub={hub} /><Address />
  </MemoryRouter>);
  expect(screen.getByText(/Unknown focus/)).toBeVisible();
  expect(screen.getByText(/12 of 70 matches/)).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Show more" }));
  expect(screen.getByText(/24 of 70 matches/)).toBeVisible();
  const entry = screen.getByRole("button", { name: "Project owner/01" });
  entry.focus();
  await user.keyboard("{Enter}");
  const panel = within(screen.getByRole("complementary"));
  expect(panel.getByRole("link", { name: /Evidence/ })).toHaveAttribute("href", "/repositories/owner/01#observations");
  await user.click(panel.getByRole("button", { name: "Focus here" }));
  expect(screen.getByText("/ecosystem?focusType=REPOSITORY&focusId=1")).toBeVisible();
  expect(screen.queryByRole("button", { name: "Focus here" })).toBeNull();
  await user.click(screen.getByRole("button", { name: /Back to previous focus/ }));
  expect(screen.getByRole("link", { name: "Open detail" })).toHaveAttribute("href", "/topics/db");
  await user.click(screen.getByRole("button", { name: "Show list" }));
  expect(screen.queryByRole("group", { name: /Ecosystem map/ })).toBeNull();
  await user.click(screen.getByRole("button", { name: /Next/ }));
  expect(screen.getByText("owner/09")).toBeVisible();
});

it("finishes the complete node stream before requesting edges", async () => {
  let finish!: () => void;
  const gate = new Promise<void>(resolve => { finish = resolve; });
  const calls: string[] = [];
  vi.stubGlobal("fetch", async (url: string) => {
    calls.push(url.split("?")[0]!);
    if (url.includes("/nodes")) {
      await gate;
      return Response.json({ total: 1, items: [hub], revision: "a" });
    }
    if (url.includes("/edges")) return Response.json({ total: 0, items: [], revision: "a" });
    return Response.json({ node_counts: { developers: 0, repositories: 0, topics: 1 },
      top_developer_centrality: [], component_count: 1, revision: "a" });
  });
  render(<MemoryRouter><EcosystemPage /></MemoryRouter>);
  await waitFor(() => expect(calls).toEqual(["/api/v1/ecosystem", "/api/v1/ecosystem/nodes"]));
  finish();
  expect(await screen.findByText(/0 of 0 edges/)).toBeVisible();
  expect(calls[2]).toBe("/api/v1/ecosystem/edges");
});

it("rejects a complete-looking graph with dangling endpoints", async () => {
  vi.stubGlobal("fetch", async (url: string) => Response.json(url.includes("/nodes")
    ? { total: 1, items: [hub] } : url.includes("/edges")
      ? { total: 1, items: [{ source: ["REPOSITORY", 1], target: ["TOPIC", 1], edge_type: "tagged_with" }] }
      : { node_counts: { developers: 0, repositories: 0, topics: 1 } }));
  render(<MemoryRouter><EcosystemPage /></MemoryRouter>);
  expect(await screen.findByRole("alert")).toHaveTextContent("Incomplete graph");
  expect(screen.getByRole("button", { name: "Retry" })).toBeVisible();
});

it("keeps the 25-cell logo static under reduced motion", async () => {
  vi.stubGlobal("matchMedia", () => ({ matches: true, addEventListener: vi.fn(), removeEventListener: vi.fn() }));
  render(<MotionProvider><Logo /></MotionProvider>);
  const replay = screen.getByRole("button", { name: /Replay logo/ });
  await waitFor(() => expect(replay).toBeDisabled());
  expect(replay.querySelectorAll("rect.pixel")).toHaveLength(25);
});
