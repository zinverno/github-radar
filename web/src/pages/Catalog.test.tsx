import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import { matchIds } from "../wrapped/personal/overlap";
import type { Profile } from "../wrapped/personal/metrics";
import Catalog from "./Catalog";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("counts a shared visible ID once in the union", () => {
  const p = { projects: [{ id: 2 }, { id: 3 }], owned: [{ id: 2 }] } as Profile;
  expect(
    matchIds(p, [
      [1, 1, null],
      [2, 2, 1],
      [3, null, 2],
    ]),
  ).toEqual({ a: 1, b: 2, both: 1, union: 2 });
});
it("offers observed intersections without a search or a model call", async () => {
  const get = vi.fn().mockResolvedValue({
    ok: true,
    json: async () => ({
      revision: "abc",
      summary: { a: 2, b: 2, both: 1, union: 3 },
      titles: { semantic: ["Поиск", "Search"], notes: ["Заметки", "Notes"] },
      pairs: [["notes/semantic", 2]],
      examples: { "notes/semantic": "example/notes" },
      areas: [],
    }),
  });
  vi.stubGlobal("fetch", get);
  render(
    <MemoryRouter>
      <Catalog page="pairs" />
    </MemoryRouter>,
  );
  expect(await screen.findByText(/Notes × Search|Заметки × Поиск/)).toBeInTheDocument();
  expect(screen.getByText("example/notes")).toBeInTheDocument();
  expect(get).toHaveBeenCalledTimes(1);
  expect(get.mock.calls[0]?.[0]).toBe("/api/v1/catalog?group=all");
});

it("renders the selected dense analysis, source evidence and the actual index", async () => {
  const item = {
    id: 1,
    name: "example/notes",
    stars: 2,
    status: "author",
    role: "other",
    descriptions: ["Подбор заметок", "Find relevant notes"],
    tasks: { notes: 1 },
    basis: { purpose: { line: 1, quote: "A notebook to keep private notes." } },
    path: "README.md",
    commit: "a".repeat(40),
  };
  const get = vi.fn().mockImplementation(async (url: string) => ({
    ok: true,
    json: async () =>
      url.includes("/project?")
        ? {
            revision: "abc",
            focus: item,
            items: [{ ...item, id: 3, name: "example/neighbor", score: 0.96 }],
          }
        : {
            revision: "abc",
            titles: { notes: ["Заметки", "Notes"] },
            pairs: [],
            areas: [],
            summary: {
              a: 3,
              b: 3,
              both: 2,
              union: 4,
              method: "router",
              index: "test/dense",
              dimensions: 2,
              partial: true,
            },
          },
  }));
  vi.stubGlobal("fetch", get);
  render(
    <MemoryRouter initialEntries={["/ecosystem?id=1"]}>
      <Catalog page="map" />
    </MemoryRouter>,
  );
  expect(await screen.findAllByText("example/neighbor")).toHaveLength(2);
  expect(screen.getAllByText(/Подбор заметок|Find relevant notes/)).toHaveLength(2);
  expect(screen.getByText(/A notebook to keep private notes/)).toBeInTheDocument();
  expect(screen.getByRole("link", { name: /Purpose|Назначение/ })).toHaveAttribute(
    "href",
    "https://github.com/example/notes/blob/" + "a".repeat(40) + "/README.md?plain=1#L1",
  );
  expect(screen.getAllByText(/test\/dense/).length).toBeGreaterThan(0);
  expect(screen.getByText(/Точность не подтверждена|accuracy is unverified/)).toBeInTheDocument();
  expect(screen.queryByText(/TF-IDF/)).toBeNull();
});

it("keeps local semantic search and the role filter in the URL", async () => {
  const get = vi.fn().mockImplementation(async (url: string) => ({
    ok: true,
    json: async () => url.includes("/projects?")
      ? { revision: "v", items: [{
          id: 1, name: "test/project", status: "author", role: "pending",
          score: 0.73, stars: 4, area: "notes", suggested: true, tasks: []
        }], semantic: true, total: 1 }
      : { revision: "v", textSearch: true, titles: {notes:["Заметки", "Notes"]},
          pairs: [], areas: [], summary: {a:1, b:1, both:1, union:1, textCoverage:1, method:"router"} },
  }));
  vi.stubGlobal("fetch", get);
  render(
    <MemoryRouter initialEntries={["/repositories?semantic=true&q=idea&role=pending"]}>
      <Catalog page="projects" />
    </MemoryRouter>,
  );
  expect(await screen.findByText("test/project")).toBeInTheDocument();
  expect(screen.getByText(/0\.73/)).toBeInTheDocument();
  expect(screen.getByText(/Suggested area|Возможная область/)).toBeInTheDocument();
  expect(screen.getByRole("checkbox", { name: /MiniLM/ })).toBeChecked();
  expect(screen.getByRole("combobox")).toHaveValue("pending");
  expect(get.mock.calls[1]?.[0]).toContain("semantic=true&q=idea&role=pending");
});

it("labels automatic claims separately from checks and links the winning README section", async () => {
  const get = vi.fn().mockImplementation(async (url: string) => ({
    ok: true,
    json: async () => url.includes("/projects?")
      ? { revision: "v", items: [{
          id: 2, name: "test/late", status: "author", role: "other", roleOrigin: "automatic",
          automaticFields: ["role", "en"], verifiedFields: ["tasks.0"], disputedFields: ["technology.0"],
          descriptions: ["Заметки", "Notes"], commit: "a".repeat(40), path: "docs/READ ME.md",
          matchLine: 300, score: 0.62, stars: 4, area: "notes", tasks: ["notes"]
        }], semantic: true, total: 1 }
      : { revision: "v", textSearch: true, titles: {notes:["Заметки", "Notes"]},
          pairs: [], areas: [], summary: {a:1, b:1, both:1, union:1, textCoverage:1,
          passages:{count:402}, method:"router"} },
  }));
  vi.stubGlobal("fetch", get);
  render(
    <MemoryRouter initialEntries={["/repositories?semantic=true&q=test&origin=automatic"]}>
      <Catalog page="projects" />
    </MemoryRouter>,
  );
  expect(await screen.findByText("test/late")).toBeInTheDocument();
  expect(screen.getByRole("combobox", {name:/Источник роли|Role source/})).toHaveValue("automatic");
  expect(screen.getByText(/Скрытые утверждения|Hidden claims/)).toBeInTheDocument();
  expect(screen.getByText(/Человек их не проверял|No human review/)).toBeInTheDocument();
  expect(screen.getByRole("link", {name:/README L300/})).toHaveAttribute(
    "href", "https://github.com/test/late/blob/" + "a".repeat(40) + "/docs/READ%20ME.md?plain=1#L300"
  );
  expect(get.mock.calls[1]?.[0]).toContain("origin=automatic");
});
