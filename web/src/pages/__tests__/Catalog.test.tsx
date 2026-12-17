import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import Catalog from "../Catalog";

afterEach(() => vi.unstubAllGlobals());

it("follows a README neighbor link and keeps the seed while filtering in the same edition", async () => {
  const overview = {
    revision: "r1",
    summary: { method: "router", rules: "r11.4", partial: true, index: "Index", a: 2, b: 2, both: 2, union: 2 },
    titles: {},
    pairs: [],
  };
  const entry = { id: 1, name: "test/one", indexed: true, status: "author", role: "other", tasks: [], stars: 45 };
  const requests: URL[] = [];
  vi.stubGlobal("fetch", async (path: string) => {
    const url = new URL(path, "https://example.test");
    requests.push(url);
    if (url.pathname === "/api/v1/catalog") return Response.json(overview);
    const similar = url.searchParams.get("similarTo") === "1";
    return Response.json({
      revision: "r1", total: 1, seed: similar ? entry : null,
      items: similar ? [{ ...entry, id: 2, name: "test/two", score: 0.75, analysisStatus: "disputed" }] : [entry],
    });
  });
  const user = userEvent.setup();
  render(<MemoryRouter initialEntries={["/repositories?group=b"]}><Catalog page="projects" /></MemoryRouter>);
  await user.click(await screen.findByRole("link", { name: "Similar READMEs" }));
  expect(await screen.findByText(/README similarity 0.75/)).toBeInTheDocument();
  expect(screen.getByText("Disputed finding")).toBeInTheDocument();
  await user.type(screen.getByLabelText("Language"), "Go");
  await user.click(screen.getByRole("checkbox"));
  await user.click(screen.getByRole("button", { name: "Search" }));
  await waitFor(() => expect(Object.fromEntries(requests.at(-1)!.searchParams)).toMatchObject({
    group: "b", similarTo: "1", language: "Go", indexed: "true", rev: "r1",
  }));
  expect(requests.at(-1)!.searchParams.has("ceiling")).toBe(false);
  await user.click(await screen.findByText("Clear similarity filter"));
  await waitFor(() => expect(requests.at(-1)!.searchParams.has("similarTo")).toBe(false));
  expect(requests.every(url => url.pathname.startsWith("/api/v1/catalog"))).toBe(true);
});

it("keeps a rejected analysis separate from a pending request on a direct link", async () => {
  const overview = {
    revision: "r2",
    summary: { method: "router", rules: "r11.7", partial: true, a: 1, b: 1, both: 1, union: 1 },
    titles: {}, pairs: [],
  };
  vi.stubGlobal("fetch", async (path: string) => {
    const url = new URL(path, "https://example.test");
    if (url.pathname === "/api/v1/catalog") return Response.json(overview);
    expect(url.searchParams.get("role")).toBe("failed");
    return Response.json({ revision: "r2", total: 1, items: [
      { id: 1, name: "test/one", indexed: true, status: "author", role: "failed",
        analysisStatus: "invalid", tasks: [], stars: 45 },
    ] });
  });
  render(<MemoryRouter initialEntries={["/repositories?group=b&role=failed"]}><Catalog page="projects" /></MemoryRouter>);
  expect(await screen.findByText(/rejected response/)).toBeInTheDocument();
  expect(screen.getByLabelText("AI role")).toHaveValue("failed");
  expect(screen.getByRole("option", { name: "Awaiting analysis" })).toHaveValue("pending");
});

it("keeps binary, role and provenance independent across samples", async () => {
  const requests: URL[] = [];
  vi.stubGlobal("fetch", async (path: string) => {
    const url = new URL(path, "https://example.test");
    requests.push(url);
    if (url.pathname === "/api/v1/catalog") return Response.json({
      revision: "r3", titles: {}, pairs: [],
      summary: { method: "router", rules: "r11.8", partial: true, binaryPassed: false,
        passages: {count: 19}, a: 10, b: 12, both: 1, union: 21 },
    });
    return Response.json({ revision: "r3", total: 1, items: [
      { id: 1, name: "test/one", classification: "ai", role: "auxiliary", roleOrigin: "automatic",
        technologies: ["Rust"], stars: 45, tasks: [], status: "author", automaticFields: ["role"] },
    ] });
  });
  const user = userEvent.setup();
  render(<MemoryRouter initialEntries={["/repositories?offset=20"]}><Catalog page="projects" /></MemoryRouter>);
  expect(await screen.findByText(/binary check failed/i)).toBeInTheDocument();
  await user.selectOptions(await screen.findByLabelText("AI classification"), "ai");
  await user.selectOptions(screen.getByLabelText("Detailed role"), "auxiliary");
  await user.selectOptions(screen.getByLabelText("Role source"), "automatic");
  await user.type(screen.getByLabelText("Technology"), "rust");
  await user.click(screen.getByRole("button", {name: "Search"}));
  await user.click(await screen.findByRole("button", {name: /In both/}));
  await waitFor(() => expect(Object.fromEntries(requests.at(-1)!.searchParams)).toMatchObject({
    group: "both", classification: "ai", role: "auxiliary", origin: "automatic", technology: "rust",
  }));
  expect(requests.at(-1)!.searchParams.has("offset")).toBe(false);
  expect(await screen.findByText("Additional AI feature", {selector: "article strong"})).toBeInTheDocument();
  expect(screen.getByRole("link", {name: "On map"})).toHaveAttribute("href", "/ecosystem?group=both&classification=ai&id=1");
});

it("keeps a binary-only Pro result separate from the detailed Flash role", async () => {
  const calls: URL[] = [];
  vi.stubGlobal("fetch", async (path: string) => {
    const url = new URL(path, "https://example.test");
    calls.push(url);
    if (url.pathname === "/api/v1/catalog") return Response.json({
      revision: "r4", titles: {}, pairs: [],
      summary: { method: "router", rules: "r11.9", partial: true, binaryPassed: true,
        binaryControl: {correct: 91, total: 99},
        a: 1, b: 1, both: 1, union: 1 },
    });
    return Response.json({ revision: "r4", total: 1, items: [
      { id: 8, name: "test/notes", classification: "ai", role: "ai-only", roleOrigin: "automatic",
        classificationSource: "pro", binaryReview: "AI", stars: 4, tasks: [], status: "author",
        automaticFields: ["classification"], disputedFields: ["role"] },
    ] });
  });
  const user = userEvent.setup();
  render(<MemoryRouter initialEntries={["/repositories?group=both&role=ai-only"]}>
    <Catalog page="projects" />
  </MemoryRouter>);
  expect(await screen.findByText("AI, role unspecified", {selector: "article strong"})).toBeVisible();
  expect(screen.getByText(/DeepSeek Pro/)).toBeInTheDocument();
  expect(screen.getByText(/matched Codex on 91 of 99/)).toHaveTextContent("No independent human review");
  expect(screen.getByLabelText("Detailed role")).toHaveValue("ai-only");
  expect(calls.at(-1)!.searchParams.get("role")).toBe("ai-only");
  await user.click(screen.getByText(/Field provenance/));
  expect(screen.getByText(/no detailed role assigned/)).toBeVisible();
  expect(screen.getByText(/Hidden claims/)).toHaveTextContent("AI role");
  expect(screen.queryByText("Additional AI feature", {selector: "article strong"})).toBeNull();
});

it("distinguishes the current GitHub search from the older classifier evaluation", async () => {
  vi.stubGlobal("fetch", async () => Response.json({
    revision: "expanded", titles: {}, pairs: [], areas: [],
    summary: { method: "router", rules: "r12", partial: true, preview: true,
      binaryPassed: true, binaryControl: {correct: 90, total: 95},
      searchGaps: 0, controlEdition: "r11.9", a: 5000, b: 5000, both: 200, union: 9800 },
  }));
  render(<MemoryRouter><Catalog page="home" /></MemoryRouter>);
  expect(await screen.findByText(/Preview based on GitHub Search results/)).toBeVisible();
  expect(screen.getByText(/R11.9 sample/)).toHaveTextContent("90 of 95");
  expect(screen.queryByText(/search gaps remain/)).toBeNull();
});

it("filters owner decisions independently of a disputed model card", async () => {
  const calls: URL[] = [];
  vi.stubGlobal("fetch", async (path: string) => {
    const url = new URL(path, "https://example.test");
    calls.push(url);
    if (url.pathname === "/api/v1/catalog") return Response.json({
      revision: "r14", titles: {}, pairs: [],
      summary: { method: "router", rules: "r14", binaryPassed: true, passages: {count: 1}, a: 1, b: 1, both: 1, union: 1 },
    });
    return Response.json({ revision: "r14", total: 1, items: [
      { id: 8, name: "test/notes", classification: "ai", role: "auxiliary",
        roleOrigin: "human_review", classificationSource: "human_review",
        analysisStatus: "disputed", stars: 4, tasks: [], status: "author" },
    ] });
  });
  render(<MemoryRouter initialEntries={["/repositories?origin=human_review"]}>
    <Catalog page="projects" />
  </MemoryRouter>);
  expect(await screen.findByText("Additional AI feature", {selector: "article strong"})).toBeVisible();
  expect(screen.getByLabelText("Role source")).toHaveValue("human_review");
  expect(calls.at(-1)!.searchParams.get("origin")).toBe("human_review");
  expect(document.querySelector("article")).toHaveTextContent("Owner review");
  expect(document.querySelector("article")).not.toHaveTextContent(/DeepSeek|Disputed finding|No human review/);
  expect(document.querySelector("article")).toHaveTextContent("The owner reviewed the project role");
});
