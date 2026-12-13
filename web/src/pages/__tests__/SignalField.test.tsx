import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import { CatalogSearch } from "../../components/CatalogSearch";
import { EcoGraph } from "../../components/EcoGraph";
import masks from "../../brand/masks.json";
import favicon from "../../brand/signal.svg?raw";
import { identicon, maskPath } from "../../lib/identicon";
import { RepositoriesPage } from "../RepositoriesPage";
import { TopicsPage } from "../TopicsPage";
import { FieldArt, IdenticonField, Logo, Mark } from "../../components/IdenticonField";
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
    repositories: [{ id: 11, full_name: "one/two" }], topics: [{ name: "tools" }], developers: [{ login: "one" }],
  }));
  vi.stubGlobal("fetch", fetcher);
  render(<MemoryRouter><CatalogSearch /><Address /></MemoryRouter>);
  await user.keyboard("{Control>}k{/Control}");
  const input = screen.getByRole("combobox");
  expect(input).toHaveFocus();
  await user.type(input, "%_");
  await screen.findByRole("option", { name: "Projects, one/two" });
  expect(fetcher.mock.calls[0]?.[0]).toBe("/api/v1/search?q=%25_&limit=8");
  const options = screen.getAllByRole("option");
  expect(options).toHaveLength(3);
  expect(options.map(option => option.querySelector("path")?.getAttribute("d"))).toEqual(
    ["REPOSITORY:11", "TOPIC:tools", "DEVELOPER:one"].map(seed => identicon(seed).path),
  );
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
  expect(entry.querySelector("path")).toHaveAttribute("d", identicon("REPOSITORY:1").path);
  expect(screen.getByRole("button", { name: "Topic db" }).querySelector("path"))
    .toHaveAttribute("d", identicon("TOPIC:db").path);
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
  const cells = [...replay.querySelectorAll("rect.pixel")];
  expect(cells).toHaveLength(25);
  expect(replay.querySelector("svg")).toHaveAttribute("shape-rendering", "crispEdges");
  for (const [i, cell] of cells.entries()) {
    expect(["x", "y", "width", "height"].map(key => Number(cell.getAttribute(key))))
      .toEqual([i % 5, Math.floor(i / 5), 1, 1]);
    expect(cell).toHaveClass(`scan-${masks["logo-scan"].join("")[i]}`, `link-${masks["logo-link"].join("")[i]}`);
  }
  expect(cells.map(cell => cell.getAttribute("opacity")).join("")).toBe(masks["logo-signal"].join(""));
  expect(favicon).toContain(`d="${maskPath(masks["logo-signal"])}"`);
});

it("joins adjacent cells without filling negative space or adding inner strokes", () => {
  expect(maskPath(["11111", "00000", "11011"])).toBe("M0 0h5v1H0zM0 2h2v1H0zM3 2h2v1H3z");
  const { container } = render(<Mark name="projects" />);
  expect(container.querySelector("svg")).toHaveAttribute("viewBox", "0 0 5 5");
  expect(container.querySelector("svg")).toHaveAttribute("shape-rendering", "crispEdges");
  expect(container.querySelector("path")).toHaveAttribute("d", maskPath(masks.projects));
  expect(container.querySelector("[stroke]")).toBeNull();
  const projects = Array.from({ length: 64 }, (_, i) => identicon(`REPOSITORY:${i}`));
  expect(new Set(projects.map(p => p.color)).size).toBe(8);
  expect(identicon("TOPIC:some")).not.toEqual(identicon("DEVELOPER:some"));
});

it("repeats the field horizontally behind a stationary fade, with staggered masks on the same grid", () => {
  const { container } = render(<FieldArt />);
  const svg = container.querySelector("svg")!;
  const tile = svg.querySelector("g")!;
  const repeat = svg.querySelector("use")!;
  const fade = svg.querySelector("mask")!;
  expect(svg.closest(".field-art")).toHaveAttribute("aria-hidden", "true");
  expect(svg).toHaveAttribute("shape-rendering", "crispEdges");
  expect(svg.parentElement!.style.maskImage).toContain(`#${fade.id}`);
  expect(repeat).toHaveAttribute("href", `#${tile.id}`);
  expect(repeat).toHaveAttribute("x", fade.getAttribute("width"));
  expect(Number(repeat.getAttribute("x")) * 2).toBe(Number(svg.getAttribute("width")));
  expect(repeat).not.toHaveAttribute("y");
  expect(tile.children).toHaveLength(60);
  expect(tile.querySelectorAll(".field-swap")).toHaveLength(20);
  const phases = new Set<string>();
  for (const [i, mark] of [...tile.children].entries()) {
    const base = identicon(`field:${i}`).path;
    expect(mark.firstElementChild ?? mark).toHaveAttribute("d", base);
    if (i % 3 !== 2) continue;
    const next = mark.querySelector<SVGPathElement>(".field-swap")!;
    expect(next).toHaveAttribute("d", base + identicon(`field:${i}:alt`).path);
    expect(next).toHaveAttribute("opacity", "0");
    expect(mark.querySelector("[transform], [stroke]")).toBeNull();
    phases.add(next.style.animationDelay);
  }
  expect(phases.size).toBeGreaterThan(1);
});

it("resumes a hidden field only if the user did not pause it", () => {
  const hidden = vi.spyOn(document, "hidden", "get");
  function visibility(value: boolean) {
    hidden.mockReturnValue(value);
    fireEvent(document, new Event("visibilitychange"));
  }
  try {
    render(<MotionProvider><IdenticonField /><FieldArt /></MotionProvider>);
    visibility(true);
    expect(document.body).toHaveClass("motion-paused");
    visibility(false);
    expect(document.body).not.toHaveClass("motion-paused");
    fireEvent.click(screen.getByRole("button", { name: /background animation/ }));
    visibility(true);
    visibility(false);
    expect(document.body).toHaveClass("motion-paused");
  } finally {
    hidden.mockRestore();
  }
});

it("keeps literal page filtering local, expands tags and resets filters independently of sort and density", async () => {
  const row = { id: 11, full_name: "org/test", topics: ["a", "b", "c", "d"], description: "100%_ready", stars: 0 };
  const fetcher = vi.fn(async (url: string) => Response.json({
    items: [row], limit: 25, offset: Number(new URL(url, "http://localhost").searchParams.get("offset")), total: 26,
  }));
  vi.stubGlobal("fetch", fetcher);
  render(<MemoryRouter initialEntries={["/repositories?offset=25&language=Go"]}><RepositoriesPage /><Address /></MemoryRouter>);
  const user = userEvent.setup();
  await screen.findByText("org/test");
  const tile = document.querySelector(".project-row .identicon-tile");
  expect(tile).toHaveAttribute("fill", identicon("REPOSITORY:11").color);
  expect(tile?.querySelector("path")).toHaveAttribute("d", identicon("REPOSITORY:11").path);
  const input = screen.getByLabelText("Filter this page");
  await user.type(input, "%_");
  await user.click(screen.getByRole("button", { name: "Show 1 more topics" }));
  expect(screen.getByRole("link", { name: "d" })).toHaveAttribute("href", "/topics/d");
  await user.click(screen.getByRole("button", { name: "Show fewer topics" }));
  expect(screen.queryByRole("link", { name: "d" })).toBeNull();
  expect(fetcher).toHaveBeenCalledTimes(1);
  await user.selectOptions(screen.getByLabelText("Sort projects"), "forks:asc");
  const query = new URL(fetcher.mock.calls.at(-1)![0], "http://localhost").searchParams;
  expect(Object.fromEntries(query)).toMatchObject({ order: "asc", sort: "forks", offset: "0", language: "Go" });
  expect(query.has("filter")).toBe(false);
  await user.click(screen.getByRole("button", { name: "Compact view" }));
  await user.click(screen.getByRole("button", { name: "Reset filters" }));
  expect(screen.getByText("/repositories?sort=forks&order=asc&view=compact")).toBeVisible();
  expect(input).toHaveValue("");
  expect(fetcher).toHaveBeenCalledTimes(3);
});

it("resets topic controls on the current server page without dropping unrelated URL state", async () => {
  const fetcher = vi.fn(async () => Response.json({
    items: [{ name: "tools", repository_count: 2 }], limit: 40, offset: 40, total: 41,
  }));
  vi.stubGlobal("fetch", fetcher);
  render(<MemoryRouter initialEntries={["/topics?offset=40&filter=%25&order=name&view=all"]}><TopicsPage /><Address /></MemoryRouter>);
  fireEvent.click(await screen.findByRole("button", { name: "Reset filters" }));
  expect(screen.getByText("/topics?offset=40&view=all")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: /tools/ }).querySelector("path")).toHaveAttribute("d", identicon("TOPIC:tools").path);
  expect(fetcher).toHaveBeenCalledTimes(1);
});
