import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import { ExplorePage } from "../ExplorePage";

afterEach(() => vi.unstubAllGlobals());

function dashboard(total: number) {
  const request = vi.fn(async () => Response.json({
    tracked_repositories: total, repositories_with_momentum: 0, repositories: [], topics: [],
    freshness: { newest_observation_at: total ? "2025-01-08T03:00:00+03:00" : null, stale_days: null },
    reference_time: "2025-01-08T03:00:00+03:00", window_days: 7,
    ecosystem: { developers: 0, topics: 2, edges: { owns: 0, contributes_to: 0, tagged_with: 3 } },
    developers: { emerging: [], emerging_count: 0 },
    topic_hub: total ? {
      topic: "cache", degree: 1, repositories: 2,
      intersection: { topic: "db", shared_repositories: 1, examples: ["org/example"] },
    } : null,
    recent_push: total ? {
      full_name: "org/push", pushed_at: "2025-01-07T06:00:00Z", captured_at: "2025-01-08T00:00:00Z",
      start: "2025-01-01T00:00:00Z", end: "2025-01-08T00:00:00Z", known: 1, in_window: 1,
    } : null,
  }));
  vi.stubGlobal("fetch", request);
  render(
    <MemoryRouter>
      <Routes>
        <Route path="/" element={<ExplorePage />} />
        <Route path="/repositories/org/example" element={<p>Example evidence</p>} />
      </Routes>
    </MemoryRouter>,
  );
  return request;
}

it("links to Wrapped without a separate dashboard request", async () => {
  const request = dashboard(2);
  expect(await screen.findByRole("link", { name: "Wrapped 2026" })).toHaveAttribute("href", "/wrapped/2026");
  expect(request).toHaveBeenCalledTimes(1);
});

it("links measured graph and push evidence without loading extra endpoints", async () => {
  const request = dashboard(2);
  const group = within(await screen.findByRole("region", { name: "Repository signals" }));
  expect(group.getByTitle("2025-01-08T03:00:00+03:00")).toHaveTextContent("2025-01-08 00:00:00 UTC");
  expect(group.getByRole("link", { name: "db" })).toHaveAttribute("href", "/topics/db");
  expect(group.getByRole("link", { name: "org/push" })).toHaveAttribute("href", "/repositories/org/push");
  const user = userEvent.setup();
  await user.click(group.getByText("Push coverage"));
  expect(group.getByText(/1 of 2 with valid dates/)).toBeVisible();
  expect(group.getByText("2025-01-01 00:00:00 UTC")).toBeVisible();
  const examples = group.getByText("Repository examples");
  examples.focus();
  await user.keyboard("{Enter}");
  await user.click(group.getByRole("link", { name: "org/example" }));
  expect(screen.getByText("Example evidence")).toBeInTheDocument();
  expect(request).toHaveBeenCalledTimes(1);
});

it("shows no signal or freshness claim for an empty dataset", async () => {
  dashboard(0);
  await screen.findByText(/No tracked repositories yet/);
  expect(screen.queryByText("Repository signals")).not.toBeInTheDocument();
  expect(screen.getByText(/No observations yet/)).toBeInTheDocument();
  expect(screen.queryByText(/Dataset is up to date/)).not.toBeInTheDocument();
});
