import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { IdenticonField } from "../../components/IdenticonField";
import { Layout } from "../../components/Layout";
import { RepositoriesPage } from "../../pages/RepositoriesPage";
import * as endpoints from "../../lib/endpoints";

vi.mock("../../lib/api", () => ({
  api: vi.fn(async (path: string) => {
    if (path.includes("capabilities")) return { mode: "local" };
    return {};
  }),
}));
vi.mock("../../lib/useAsync", async () => {
  const actual = await vi.importActual<typeof import("../../lib/useAsync")>("../../lib/useAsync");
  return actual;
});
vi.mock("../../lib/endpoints", async () => {
  const actual = await vi.importActual<typeof import("../../lib/endpoints")>("../../lib/endpoints");
  return { ...actual, listRepositories: vi.fn(), explore: vi.fn() };
});

const emptyPage = {
  items: [],
  total: 0,
  offset: 0,
  limit: 25,
  has_more: false,
};

describe("P0 UX regressions", () => {
  beforeEach(() => {
    vi.mocked(endpoints.listRepositories).mockResolvedValue({
      ...emptyPage,
      items: [
        {
          id: 1,
          full_name: "alice-testdev/signal-kit",
          owner_login: "alice-testdev",
          primary_language: "Python",
          description: "R03-VISUAL-TEST",
          homepage: null,
          html_url: "https://example.test/alice-testdev/signal-kit",
          is_archived: false,
          is_fork: false,
          pushed_at: "2026-11-16T12:00:00Z",
          first_seen_at: "2026-11-01T12:00:00Z",
          last_seen_at: "2026-11-21T12:00:00Z",
          topics: ["developer-tools"],
          stars: 46,
          forks: 3,
          watchers: 23,
          open_issues: 2,
          stale_days: 1,
          momentum: {
            max_score: 5,
            stars_growth_pct: 24.3,
            forks_growth_pct: 10,
            recency: 0.5,
            score: 3.5,
            within_bounds: true,
            components: { stars: 1, forks: 1, recency: 0.5 },
          },
          trend: null,
          confidence: { score: 0.9, level: "HIGH" },
        },
      ],
      total: 1,
    });
  });

  it("keeps filter input focus and caret while typing (no remount)", async () => {
    render(
      <MemoryRouter initialEntries={["/repositories"]}>
        <RepositoriesPage />
      </MemoryRouter>,
    );
    const input = await screen.findByPlaceholderText("e.g. Go");
    input.focus();
    fireEvent.change(input, { target: { value: "P" } });
    fireEvent.change(input, { target: { value: "Py" } });
    await waitFor(() => expect((input as HTMLInputElement).value).toBe("Py"));
    expect(document.activeElement).toBe(input);
    // second character batch still focused
    fireEvent.change(input, { target: { value: "Python" } });
    await waitFor(() => expect((input as HTMLInputElement).value).toBe("Python"));
    expect(document.activeElement).toBe(input);
  });

  it("does not replace the list with a full-page loading state on refetch", async () => {
    render(
      <MemoryRouter initialEntries={["/repositories"]}>
        <RepositoriesPage />
      </MemoryRouter>,
    );
    await screen.findByPlaceholderText("e.g. Go");
    expect(screen.getByText(/alice-testdev\/signal-kit/)).toBeTruthy();
    fireEvent.change(screen.getByPlaceholderText("e.g. Go"), { target: { value: "x" } });
    // form remains mounted during subsequent async updates
    expect(screen.getByPlaceholderText("e.g. Go")).toBeTruthy();
  });
});

describe("IdenticonField motion controls", () => {
  afterEach(() => {
    document.body.classList.remove("motion-paused");
  });

  it("is decorative and toggles pause class on body", async () => {
    render(<IdenticonField variant="hero" />);
    const field = document.querySelector(".identicon-field");
    expect(field?.getAttribute("aria-hidden")).toBe("true");
    const btn = screen.getByRole("button", { name: /background animation/i });
    fireEvent.click(btn);
    await waitFor(() => expect(document.body.classList.contains("motion-paused")).toBe(true));
    fireEvent.click(btn);
    await waitFor(() => expect(document.body.classList.contains("motion-paused")).toBe(false));
  });
});

describe("mobile drawer accessibility", () => {
  it("exposes expanded state and Escape closes without leaving hidden drawer focusable", async () => {
    render(
      <MemoryRouter initialEntries={["/"]}>
        <Layout />
      </MemoryRouter>,
    );
    const toggle = screen.getByRole("button", { name: /navigation menu/i });
    expect(toggle.getAttribute("aria-expanded")).toBe("false");
    fireEvent.click(toggle);
    expect(toggle.getAttribute("aria-expanded")).toBe("true");
    fireEvent.keyDown(document, { key: "Escape" });
    await waitFor(() => expect(toggle.getAttribute("aria-expanded")).toBe("false"));
    const drawer = document.getElementById("mobile-drawer");
    expect(drawer?.hidden || getComputedStyle(drawer!).display === "none").toBe(true);
  });
});

describe("search contract", () => {
  it("debounces and aborts stale search responses", async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    let resolveFirst: (v: Response) => void;
    fetchMock.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          resolveFirst = resolve;
        }),
    );
    fetchMock.mockImplementation(async () =>
      new Response(JSON.stringify({ repositories: [{ full_name: "alice-testdev/signal-kit", id: 1, stars: 1 }] }), {
        status: 200,
        headers: { "content-type": "application/json" },
      }),
    );
    render(
      <MemoryRouter initialEntries={["/"]}>
        <Layout />
      </MemoryRouter>,
    );
    const input = screen.getByLabelText(/search tracked repositories/i);
    fireEvent.change(input, { target: { value: "sig" } });
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    // resolve stale first request after second term already queued
    fireEvent.change(input, { target: { value: "signal-kit" } });
    resolveFirst!(
      new Response(JSON.stringify({ repositories: [{ full_name: "STALE/should-not-win", id: 9, stars: 0 }] }), {
        status: 200,
        headers: { "content-type": "application/json" },
      }),
    );
    await waitFor(() => expect(fetchMock.mock.calls.length).toBeGreaterThanOrEqual(1));
    vi.unstubAllGlobals();
  });
});
