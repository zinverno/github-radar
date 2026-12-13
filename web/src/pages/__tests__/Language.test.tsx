import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import { App } from "../../App";
import { explainRu } from "../../lib/explanations";
import { formatters } from "../../lib/format";
import { preferredLanguage } from "../../lib/language";
import { observationWindowLabel } from "../../lib/trends";

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  localStorage.clear();
  document.documentElement.lang = "en";
});

it("detects the first supported language, keeps page state and persists an explicit choice", async () => {
  vi.spyOn(navigator, "languages", "get").mockReturnValue(["fr-FR", "ru-RU", "en"]);
  const fetcher = vi.fn(async (url: string) => new Response(JSON.stringify(
    url.endsWith("/capabilities") ? { mode: "public" } :
      { items: [1, 2, 5, 11, 21].map(n => ({ name: `Projects-${n}`, repository_count: n })), total: 45, offset: 40, limit: 40 },
  )));
  vi.stubGlobal("fetch", fetcher);
  const app = <MemoryRouter initialEntries={["/topics?offset=40"]}><App /></MemoryRouter>;
  const view = render(app);
  expect(await screen.findByText("41–45 из 45")).toBeVisible();
  expect(screen.getByRole("button", { name: "Русский", pressed: true })).toBeVisible();
  expect(document.documentElement.lang).toBe("ru");
  for (const text of ["1 проект", "2 проекта", "5 проектов", "11 проектов", "21 проект"]) {
    expect(screen.getByText(text)).toBeVisible();
  }
  expect(screen.getByText("Projects-11").closest("a")).toHaveAttribute("href", "/topics/Projects-11");
  fireEvent.click(screen.getByRole("button", { name: "English" }));
  expect(screen.getByText("41–45 of 45")).toBeVisible();
  expect(document.documentElement.lang).toBe("en");
  expect(fetcher).toHaveBeenCalledTimes(2);
  view.unmount();
  render(app);
  expect(await screen.findByText("41–45 of 45")).toBeVisible();
});

it("falls back safely without storage and localizes errors", async () => {
  vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => { throw new Error("disabled"); });
  vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => { throw new Error("disabled"); });
  vi.spyOn(navigator, "languages", "get").mockReturnValue(["en-GB"]);
  expect(preferredLanguage()).toBe("en");
  vi.stubGlobal("fetch", vi.fn(async (url: string) => url.endsWith("/capabilities")
    ? new Response('{"mode":"public"}') : new Response("busy", { status: 503 })));
  render(<MemoryRouter><App /></MemoryRouter>);
  expect(await screen.findByRole("alert")).toHaveTextContent("HTTP 503");
  fireEvent.click(screen.getByRole("button", { name: "Русский" }));
  expect(screen.getByRole("alert")).toHaveTextContent("Сервис занят");
  expect(screen.getByRole("button", { name: "Повторить" })).toBeVisible();
});

it("localizes measured values, distinguishes missing and partial windows and keeps UTC", () => {
  const f = formatters("ru");
  expect(f.score(0.5)).toBe("0,50");
  expect(f.pct(0.125)).toMatch(/^\+12,5\s*%$/);
  expect(f.pct(null)).toBe("—");
  expect(f.preciseTime("2026-03-10T02:05:21+03:00")).toMatch(/9 мар.*23:05:21 UTC/);
  expect(f.preciseTime("2026-03-09T23:05:21")).toBe(f.preciseTime("2026-03-09T23:05:21Z"));
  expect(observationWindowLabel(null, 7, "ru")).toContain("нет данных");
  expect(observationWindowLabel({ start: null, end: null, span_days: 1.5, complete: false }, 7, "ru"))
    .toContain("1,5 дн. · частичный охват");
  const source = "Star growth of +2.10% over 1.5 observed days (requested 7 days; partial coverage) is at or above +2%.";
  expect(explainRu(source)).toContain("+2,10% за 1,5 дн. наблюдений");
  expect(explainRu(source)).toContain("частичный охват");
  expect(explainRu("Unknown upstream format.")).toBe("Unknown upstream format.");
});
