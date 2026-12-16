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
