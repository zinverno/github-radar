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
  const get = vi
    .fn()
    .mockResolvedValue({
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
