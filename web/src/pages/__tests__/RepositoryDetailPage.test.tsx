import { render, screen, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import * as endpoints from "../../lib/endpoints";
import type { FieldDelta, RepositoryDetail } from "../../lib/types";
import { RepositoryDetailPage } from "../RepositoryDetailPage";

function detail(days: number | null, change: number): RepositoryDetail {
  const end = "2026-10-16T12:00:00Z";
  const start = new Date(Date.parse(end) - (days ?? 0) * 86400000).toISOString();
  const delta: FieldDelta | null = days === null ? null : {
    field: "stars", window_days: 7, base_value: 100, current_value: 100 + change,
    delta: change, per_day: change / days, growth_pct: change, base_gap_hours: 0,
    window: { span_days: days, complete: days === 7, start, end }, available: true,
  };
  return {
    id: 1, github_id: 1, full_name: "octo/one", owner_login: "octo", owner_id: null,
    name: "one", description: null, html_url: "https://github.com/octo/one", homepage: null,
    default_branch: "main", primary_language: null, visibility: "public",
    flags: { fork: false, archived: false, disabled: false, template: false },
    created_at: null, updated_at: null, pushed_at: null, first_seen_at: start, last_seen_at: end,
    stale_days: 0, topics: [], snapshot_count: days === null ? 1 : 2,
    metrics: {
      latest_captured_at: end, latest_pushed_at: null, snapshot_count: days === null ? 1 : 2,
      latest_counts: { stars: 100 + change, forks: 10 }, history_days: days,
      stars_7d: delta, stars_30d: delta && {
        ...delta, window_days: 30, window: { ...delta.window, complete: false },
      },
    },
    momentum: null, confidence: null,
    trend: {
      trend: days === null ? "new" : "steady", label: "Steady",
      explanation: days === null ? "Not enough history" : `Observed over ${days} days`,
      growth_pct: delta?.growth_pct ?? null, recency: 1, window_days: 7, window: delta?.window ?? null,
    },
    stars_7d: delta?.delta ?? null, stars_30d: delta?.delta ?? null,
    contributors: [], graph: null, bridge: null,
  };
}

describe("RepositoryDetailPage observation coverage (synthetic snapshots)", () => {
  it.each<[number | null, number]>([[null, 0], [2, 0], [2, 10], [7, 0], [7, 10]])(
    "distinguishes %s observed days and %s growth",
    async (days, change) => {
      vi.spyOn(endpoints, "repositoryDetail").mockResolvedValue(detail(days, change));
      render(
        <MemoryRouter initialEntries={["/repositories/octo/one"]}>
          <Routes><Route path="/repositories/:owner/:name" element={<RepositoryDetailPage />} /></Routes>
        </MemoryRouter>,
      );
      const coverage = await screen.findByText("Star coverage (7d requested)");
      const card = screen.getByRole("region", {
        name: days === null ? "Insufficient evidence" : "Observed star change",
      });
      expect(within(card).getByRole("link")).toHaveAttribute("href", "#observations");
      expect(document.getElementById("observations")).toHaveTextContent("2026-10-16 12:00:00 UTC");
      if (days === null) {
        expect(card).toHaveTextContent("Star growth unavailable");
        expect(card).toHaveTextContent("1 snapshot");
        expect(card).not.toHaveTextContent("%");
        expect(document.getElementById("observations")).not.toHaveTextContent("Baseline");
      } else {
        expect(card).toHaveTextContent(days === 7 ? "7d observed; complete" : "2d observed; partial");
        expect(card).toHaveTextContent(change ? "+10 stars · +10.0%" : "0 stars · 0.0%");
        expect(document.getElementById("observations")).toHaveTextContent("Baseline");
      }
      expect(coverage.parentElement).toHaveTextContent(days === null
        ? "unavailable (7d requested)"
        : `${days}d observed; ${days === 7 ? "complete" : "partial"} coverage (7d requested)`);
      expect(screen.getByText("Star delta (7d requested)").parentElement)
        .toHaveTextContent(days === null ? "—" : String(change));
      expect(screen.getByText("Observed star growth").parentElement)
        .toHaveTextContent(days === null ? "—" : `${change === 0 ? "0.0" : "+10.0"}%`);
      if (days === 2) expect(screen.getByText("Steady · partial")).toBeInTheDocument();
      expect(screen.queryByText("Stars growth (7d)")).not.toBeInTheDocument();
    },
  );

  it("keeps the absolute change from a zero base without inventing a percentage", async () => {
    const repo = detail(7, 10);
    repo.metrics.stars_7d = { ...repo.metrics.stars_7d!, base_value: 0, current_value: 10, growth_pct: null };
    repo.metrics.latest_counts.stars = 10;
    vi.spyOn(endpoints, "repositoryDetail").mockResolvedValue(repo);
    render(<MemoryRouter><RepositoryDetailPage /></MemoryRouter>);
    const card = await screen.findByRole("region", { name: "Observed star change" });
    expect(card).toHaveTextContent("+10 stars");
    expect(card).toHaveTextContent("undefined from zero");
    expect(card).not.toHaveTextContent("%");
  });

  it("does not turn a tag-only bridge score into developer activity", async () => {
    const repo = detail(null, 0);
    repo.bridge = {
      repository_id: 1, full_name: repo.full_name, bridge_score: 0.12, components: {},
      missing_components: [], contributor_count: 0, topic_count: 3, small_sample: true,
      cross_topic_contributors: 0, cross_repository_contributors: 0,
      confidence: { level: "LOW", score: 0, distinct_repositories: 1, history_coverage: 0,
        recent_coverage: 0, sample_size: 0, terms: {}, explanation: null, available: false },
    };
    vi.spyOn(endpoints, "repositoryDetail").mockResolvedValue(repo);
    render(<MemoryRouter><RepositoryDetailPage /></MemoryRouter>);
    await screen.findByText("No contributors observed.");
    expect(screen.queryByText("Bridge signal")).not.toBeInTheDocument();
    expect(screen.queryByText(/connects people/)).not.toBeInTheDocument();
  });
});
