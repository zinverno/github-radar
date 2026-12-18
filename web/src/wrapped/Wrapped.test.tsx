import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { App } from "../App";
import { CatalogEnabled } from "../lib/deployment";
import records from "./records.json";
import study from "./study.json";

beforeEach(() => {
  vi.stubGlobal("fetch", vi.fn(() => { throw Error("No API expected"); }));
  Element.prototype.scrollIntoView = vi.fn();
  HTMLDialogElement.prototype.showModal = function () { this.open = true; };
  HTMLDialogElement.prototype.close = function () { this.open = false; };
  localStorage.setItem("radar.language", "en");
});
afterEach(() => {
  localStorage.removeItem("radar.language");
  Reflect.deleteProperty(Element.prototype, "scrollIntoView");
  Reflect.deleteProperty(HTMLDialogElement.prototype, "showModal");
  Reflect.deleteProperty(HTMLDialogElement.prototype, "close");
  vi.unstubAllGlobals();
});

function open(path: string) {
  return render(<CatalogEnabled.Provider value={false}>
    <MemoryRouter initialEntries={["/2026" + path]}><App /></MemoryRouter>
  </CatalogEnabled.Provider>);
}

it("binds the frozen hierarchy, ties, categories and topic intersections to the inspection list", () => {
  expect(records).toHaveLength(2027);
  expect(new Set(records.map(r => r.name).filter(Boolean)).size).toBe(2020);
  expect(records.at(-1)?.stars).toBe(study.receipt.cut);
  expect(study.receipt.witness).toEqual(study.receipt.tie);
  expect(records.filter(r => r.local)).toHaveLength(study.overlap);
  for (const g of study.depths) {
    const group = records.slice(0, g.n);
    expect(group.reduce((sum, r) => sum + r.stars, 0)).toBe(g.total);
    expect(group.filter(r => r.ai === "AI")).toHaveLength(g.ai);
    expect(group.filter(r => r.osi)).toHaveLength(g.osi);
    expect(g.other + g.unknown + g.ambiguous + g.ai).toBe(g.n);
  }
  for (const p of study.pairs) {
    expect(records.filter(r => [p.a, p.b].every(t => r.tags.split(" ").includes(t)))).toHaveLength(p.joint);
    expect(p.lift).toBeCloseTo(p.joint * records.length / (p.na * p.nb), 7);
  }
});

it("opens a deep link, changes depth, navigates by keyboard and switches to the bilingual report without the catalog API", async () => {
  open("#depth");
  fireEvent.click(await screen.findByText("Top 2027"));
  expect(screen.getByText("37%")).toBeInTheDocument();
  fireEvent.keyDown(window, { key: "ArrowRight" });
  expect(screen.getByText("Languages")).toBeInTheDocument();
  fireEvent.click(screen.getByText("Licenses"));
  expect(screen.getByText("78.8%")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", {name: "Русский"}));
  expect(screen.getByText("Лицензии")).toBeInTheDocument();
  fireEvent.click(screen.getByText("Отчёт"));
  expect(screen.getAllByRole("region")).toHaveLength(10);
  expect(screen.getByText(/2026-12-13 23:45:41 UTC · r10/)).toBeInTheDocument();
  expect(fetch).not.toHaveBeenCalled();
});

it("shares exact pair membership with the searchable index and keeps navigation keys inside the dialog", async () => {
  open("#pairs");
  fireEvent.click(await screen.findByText("android + ios"));
  fireEvent.click(screen.getByText("See shared projects"));
  const dialog = within(await screen.findByRole("dialog"));
  const query = await dialog.findByRole("searchbox");
  expect(dialog.getByText("1–20 of 21")).toBeInTheDocument();
  fireEvent.click(dialog.getByRole("button", {name:"Next"}));
  expect(dialog.getByText("21–21 of 21")).toBeInTheDocument();
  fireEvent.keyDown(query, {key:"ArrowRight"});
  fireEvent.change(query, {target:{value:"%"}});
  expect(dialog.getByText("No results")).toBeInTheDocument();
  expect(fetch).not.toHaveBeenCalled();
});

it("distinguishes monthly creation from source coverage, with no December event bar", async () => {
  open("#calendar");
  expect(await screen.findByText("Mar 2026 · 300")).toBeInTheDocument();
  fireEvent.click(screen.getByText("GitHub events"));
  expect(screen.queryByText("Dec")).toBeNull();
  expect(screen.getByText("OSSInsight · 8,092,730")).toBeInTheDocument();
  expect(screen.getByText("ClickHouse · 197,143")).toBeInTheDocument();
});

it("waits for the last row, ignores repeated input and mirrors the return trip", async () => {
  vi.stubGlobal("matchMedia", () => Object.assign(new EventTarget(), { matches: true }));
  const { container } = open("#start");
  const mosaic = () => container.querySelector<HTMLElement>(".w26-mosaic");
  const last = () => Array.from(mosaic()!.children as HTMLCollectionOf<HTMLElement>)
    .sort((a, b) => parseFloat(b.style.getPropertyValue("--lag")) - parseFloat(a.style.getPropertyValue("--lag")))[0]!;
  const next = await screen.findByRole("button", { name: "Next" });
  fireEvent.click(next);
  expect(mosaic()!.style.getPropertyValue("--edge")).toBe("100%");
  fireEvent.click(next);
  fireEvent.keyDown(window, { key: "End" });
  fireEvent.animationEnd(mosaic()!.firstElementChild!);
  expect(container.querySelector(".w26-slide")).toHaveAttribute("id", "start");
  fireEvent.animationEnd(last());
  expect(container.querySelector(".w26-slide")).toHaveAttribute("id", "leaders");
  fireEvent.animationEnd(last().querySelector("path")!);
  fireEvent.keyDown(window, { key: "ArrowRight" });
  expect(mosaic()).toHaveClass("w26-uncover");
  fireEvent.animationEnd(last());
  expect(mosaic()).toBeNull();
  fireEvent.keyDown(window, { key: "ArrowLeft" });
  expect(mosaic()!.style.getPropertyValue("--edge")).toBe("-100%");
  fireEvent.animationEnd(last());
  fireEvent.animationEnd(last());
  expect(container.querySelector(".w26-slide")).toHaveAttribute("id", "start");
  expect(mosaic()).toBeNull();
  expect(fetch).not.toHaveBeenCalled();
});

it("skips the mosaic for reduced motion, deep links and report navigation", async () => {
  const media = Object.assign(new EventTarget(), { matches: false });
  vi.stubGlobal("matchMedia", () => media);
  const { container } = open("#pairs");
  await screen.findByText("android + ios");
  expect(container.querySelector(".w26-mosaic")).toBeNull();
  fireEvent.keyDown(window, { key: "ArrowRight" });
  expect(container.querySelector(".w26-slide")).toHaveAttribute("id", "calendar");
  expect(container.querySelector(".w26-mosaic")).toBeNull();
  media.matches = true;
  fireEvent.click(screen.getByText("Report"));
  fireEvent.click(screen.getByRole("button", { name: "Previous" }));
  expect(screen.getAllByRole("region")).toHaveLength(10);
  expect(container.querySelector(".w26-mosaic")).toBeNull();
});

it("keeps the contents dialog closed while a chapter selected there is covered", async () => {
  const media = Object.assign(new EventTarget(), { matches: true });
  vi.stubGlobal("matchMedia", () => media);
  const { container } = open("#leaders");
  fireEvent.click(await screen.findByRole("button", { name: "Chapters" }));
  const dialog = screen.getByRole("dialog");
  fireEvent.click(within(dialog).getByText("Calendar"));
  expect(dialog).not.toHaveAttribute("open");
  expect(container.querySelector(".w26-mosaic")).toBeInTheDocument();
  media.matches = false;
  act(() => { media.dispatchEvent(new Event("change")); });
  expect(container.querySelector(".w26-slide")).toHaveAttribute("id", "calendar");
  expect(container.querySelector(".w26-mosaic")).toBeNull();
});

it("recovers from a lost animationend without removing the mosaic at the chapter swap", async () => {
  vi.stubGlobal("matchMedia", () => Object.assign(new EventTarget(), { matches: true }));
  const { container } = open("#leaders");
  const next = await screen.findByRole("button", { name: "Next" });
  vi.useFakeTimers();
  try {
    fireEvent.click(next);
    act(() => { vi.advanceTimersByTime(1200); });
    expect(container.querySelector(".w26-slide")).toHaveAttribute("id", "depth");
    expect(container.querySelector(".w26-mosaic")).toHaveClass("w26-uncover");
    act(() => { vi.advanceTimersByTime(1200); });
    expect(container.querySelector(".w26-mosaic")).toBeNull();
  } finally {
    vi.useRealTimers();
  }
});

it("offers both stories on the cover without starting a profile request", async () => {
  open("");
  const cta = await screen.findByRole("link", { name: "Get my Wrapped" });
  expect(cta).toHaveAttribute("href", "/wrapped/2026/personal");
  expect(screen.getByRole("button", { name: /Start the story/ })).toBeInTheDocument();
  fireEvent.click(cta);
  const input = await screen.findByRole("textbox");
  expect(input).toHaveValue("");
  fireEvent.keyDown(input, { key: "End" });
  expect(screen.queryByRole("button", { name: "Chapters" })).toBeNull();
  expect(fetch).not.toHaveBeenCalled();
});

it("resumes a shared chapter only after confirming the login and reuses the result on Back", async () => {
  const fixtures = (await import("./personal/fixtures.json")).default;
  const fetcher = vi.fn().mockResolvedValue(
    Response.json({
      ...fixtures.builder,
      synthetic: false,
      login: "Shared-test",
      verification: { checked: true, issues: [], recovered: 0, truncated: 0 },
    }),
  );
  vi.stubGlobal("fetch", fetcher);
  open("?mode=personal&profile=shared-test#archetype");
  expect(await screen.findByRole("textbox")).toHaveValue("shared-test");
  expect(fetcher).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: /View/ }));
  expect(await screen.findByRole("heading", { name: "Builder" })).toBeInTheDocument();
  expect(screen.getAllByText("High confidence")).toHaveLength(2);
  fireEvent.keyDown(window, { key: "Home" });
  expect(screen.getByRole("region", { name: "Your year in numbers" })).toBeInTheDocument();
  fireEvent.keyDown(window, { key: "End" });
  expect(screen.getByText("How we matched you")).toBeInTheDocument();
  expect(fetcher).toHaveBeenCalledTimes(1);
});

it("keeps the README audit and normalization checks independent of R10 filtering in both languages", async () => {
  const { container } = open("?mode=report#depth");
  await screen.findByText(/What did the filter miss/);
  const rows = () => [...container.querySelectorAll(".w26-rows strong")];
  const initial = rows().map(row => row.textContent);
  expect(initial).toHaveLength(10);
  expect(rows().every((row, i) => row.textContent?.startsWith(records[i]!.name) && row.querySelector("small")?.textContent)).toBe(true);
  expect(container.querySelectorAll(".w26-check[open]")).toHaveLength(3);
  const values = () => [...container.querySelectorAll(".w26-check tbody tr")].map(row =>
    [...row.querySelectorAll("td")].map(cell => cell.textContent));
  const baseline = values();
  expect(baseline.slice(0, 7)).toEqual([
    ["61", "35", "26"], ["32", "0", "32"], ["7", "2", "5"],
    ["363", "256"], ["363", "375"], ["366", "375"], ["377", "376"],
  ]);
  expect(baseline.slice(7)).toEqual([["9.00", "10.64"], ["224.56", "297.91"]]);
  fireEvent.click(screen.getAllByLabelText("Exclude explicit AI tags")[0]!);
  expect(rows().map(row => row.textContent)).toEqual([initial[1], initial[4], initial[6]]);
  expect(values()).toEqual(baseline);
  fireEvent.click(screen.getByRole("button", { name: "Русский" }));
  expect(screen.getByText(/26 из 63/)).toHaveTextContent("41,3%");
  expect(screen.getByText(/ChatGPT/)).toHaveTextContent(/51,2–70,0%.*20261214/);
  expect(screen.getByText(/В обе выборки/)).toHaveTextContent("117");
  expect(screen.getByText(/Сверили SPDX/)).toHaveTextContent(/1 598.*1 598/);
  expect(screen.getByText("StarScout")).toHaveAttribute("href", "https://arxiv.org/abs/2412.13459");
  expect(fetch).not.toHaveBeenCalled();
});

it("separates global archive coverage from the 23-month fixed sample B chart in the report", async () => {
  const { container } = open("#calendar");
  fireEvent.click(await screen.findByText("GitHub events"));
  expect(screen.getByText(/unrestricted by samples/)).toHaveTextContent("58.6×");
  expect(container.querySelector(".w26-push")).toBeNull();
  fireEvent.click(screen.getByText("Report"));
  expect(screen.getByText("Sample B · 995 projects")).toBeInTheDocument();
  const bars = container.querySelectorAll(".w26-push-year button");
  expect(bars).toHaveLength(23);
  expect(bars[0]).toHaveAccessibleName("2025-01 · 112,467");
  expect(bars[22]).toHaveAccessibleName("2026-11 · 100,009");
  expect(container.querySelector(".w26-push output")).toHaveTextContent("2026-10 · 223,387");
  fireEvent.focus(bars[11]!);
  expect(container.querySelector(".w26-push output")).toHaveTextContent("2025-12 · 69,709");
  expect(fetch).not.toHaveBeenCalled();
});
