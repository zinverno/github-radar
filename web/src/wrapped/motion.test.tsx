import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { NumberRoll } from "./NumberRoll";
import { Motion, reels } from "./motion";
import { Calendar } from "./personal/Calendar";
import { span } from "./personal/metrics";
import { overlap, sources } from "./personal/overlap";
import fixtures from "./personal/fixtures.json";
import { Chapters } from "./Chapters";

it("aligns digits across separators and decimal places in either direction", () => {
  const strips = reels("+1,477.5%", "-1,412.3%", true, false);
  const read = (end: number) => strips.map((x) => (typeof x === "string" ? x : x.at(end))).join("");
  expect(read(-1)).toBe("-1,477.5%");
  expect(read(0)).toBe("-1,412.3%");
  expect(reels("12,5×", "13,6×", false, false)).toEqual([[1], [2, 3], ",", [5, 6], "×"]);
  expect(reels("0", "0", false, true)[0]).toHaveLength(11);
});

it("resolves to the exact accessible value and cancels strips on interruptions", () => {
  const cancel = vi.fn();
  const animate = vi.fn(() => ({ cancel, onfinish: null }));
  const old = Element.prototype.animate;
  Object.defineProperty(Element.prototype, "animate", { value: animate, configurable: true });
  try {
    const roll = (n: number | null, enabled = true) => (
      <Motion.Provider value={enabled}>
        <NumberRoll ru value={n} suffix="%" decimals={1} />
      </Motion.Provider>
    );
    const { rerender, container } = render(roll(-15.2));
    expect(screen.getByRole("img")).toHaveAccessibleName("-15,2%");
    const tracks = container.querySelector(".w26-reels")!;
    expect(tracks.children).toHaveLength(3);
    rerender(roll(-15.2));
    expect(animate).toHaveBeenCalledTimes(3);
    rerender(roll(0));
    expect(cancel).toHaveBeenCalledTimes(3);
    expect(screen.getByRole("img")).toHaveAccessibleName("0%");
    rerender(roll(null));
    expect(tracks).toBeEmptyDOMElement();
    expect(screen.getByRole("img")).toHaveAccessibleName("—");
    rerender(roll(233, true));
    rerender(roll(233, false));
    expect(tracks).toBeEmptyDOMElement();
  } finally {
    if (old)
      Object.defineProperty(Element.prototype, "animate", { value: old, configurable: true, writable: true });
    else Reflect.deleteProperty(Element.prototype, "animate");
  }
});

it("exposes UTC dates without treating a day before signup or missing data as zero", () => {
  const days: (number | null)[] = Array(span).fill(0);
  days[2] = null;
  days[3] = 16;
  const { container } = render(<Calendar days={days} offset={1} ru={false} />);
  const slider = screen.getByRole("slider");
  const press = (key: string) => fireEvent.keyDown(slider, { key });
  expect(slider).toHaveAttribute("aria-valuetext", "Jan 4, 2026 · 16");
  press("Home");
  expect(slider).toHaveAttribute("aria-valuetext", "Jan 1, 2026 · Before joining");
  press("ArrowDown");
  expect(slider).toHaveAttribute("aria-valuetext", "Jan 2, 2026 · 0");
  fireEvent.click(container.querySelectorAll(".wp-calendar i")[2]!);
  expect(slider).toHaveAttribute("aria-valuetext", "Jan 3, 2026 · Unavailable");
  press("End");
  expect(slider).toHaveAttribute("aria-valuetext", "Dec 12, 2026 · 0");
});

it("restricts reading suggestions to inspected revisions outside the user's repositories", () => {
  const test = structuredClone(fixtures.builder);
  test.projects[0]!.language = "Python";
  const { suggestions, projects } = overlap(test, true);
  expect(suggestions.length).toBeGreaterThan(0);
  expect(suggestions.length).toBeLessThanOrEqual(3);
  for (const r of suggestions) {
    expect(projects.some((p) => p.id === r.id)).toBe(false);
    expect(r.common.length || r.languageMatch).toBeTruthy();
    expect(sources.find((p) => p.id === r.id)?.source).toMatch(/\/blob\/[0-9a-f]{40}\//);
  }
  expect(overlap({ ...test, owned: null, projects: null }, true).suggestions).toEqual([]);
});

it("keeps ranked rows keyed and aligns the live detail with selected data", () => {
  const chapter = (index: number, filtered = false) => (
    <Chapters
      key={index}
      index={index}
      ru={false}
      filtered={filtered}
      toggle={null}
      inspect={vi.fn()}
      go={vi.fn()}
    />
  );
  const { rerender, container } = render(chapter(2));
  const tag = container.querySelector('[data-row="claude-code"]');
  expect(container.querySelectorAll("[data-row]")[1]).toBe(tag);
  fireEvent.click(screen.getByText("Top 100"));
  expect(container.querySelectorAll("[data-row]")[0]).toBe(tag);
  rerender(chapter(3));
  fireEvent.focus(screen.getByText("TypeScript").closest("button")!);
  expect(screen.getByRole("img")).toHaveAccessibleName("469");
  rerender(chapter(4));
  fireEvent.click(screen.getByText("android + ios"));
  fireEvent.pointerEnter(screen.getByText("android"));
  expect(screen.getByText(/Only android · 36/)).toBeVisible();
  rerender(chapter(5));
  fireEvent.focus(screen.getByText("Dec"));
  expect(screen.getByText(/Dec 2026/)).toBeVisible();
});
