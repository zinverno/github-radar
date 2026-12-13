import { fireEvent, render, screen, waitFor, act } from "@testing-library/react";
import { MemoryRouter, useLocation, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { IdenticonField } from "../../components/IdenticonField";
import { Layout } from "../../components/Layout";
import { MotionProvider } from "../../components/MotionContext";
import { RepositoriesPage } from "../../pages/RepositoriesPage";
import * as endpoints from "../../lib/endpoints";

vi.mock("../../lib/api", async () => {
  const actual = await vi.importActual<typeof import("../../lib/api")>("../../lib/api");
  return {
    ...actual,
    // CatalogSearch uses the shared API wrapper. Keep the real fetch boundary under test.
    api: (path: string, init?: RequestInit) =>
      path.includes("capabilities") ? Promise.resolve({ mode: "local" }) : actual.api(path, init),
  };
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

function deferred<T>() {
  let resolve!: (v: T) => void;
  let reject!: (e: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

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
            score: 3.5,
            max_score: 5,
            stars_growth_pct: 24.3,
            forks_growth_pct: 10,
            recency: 0.5,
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

  it("keeps filter input focus while typing (no remount)", async () => {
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
    expect(screen.getByPlaceholderText("e.g. Go")).toBeTruthy();
    expect(screen.getByText(/alice-testdev\/signal-kit/)).toBeTruthy();
  });
});

describe("IdenticonField shared motion ownership", () => {
  afterEach(() => {
    document.body.classList.remove("motion-paused");
  });

  it("renders one global field and pause stops the single layer", async () => {
    render(
      <MotionProvider>
        <IdenticonField />
      </MotionProvider>,
    );
    const fields = document.querySelectorAll(".identicon-field");
    expect(fields.length).toBe(1);
    expect(document.querySelectorAll(".identicon-field__layer--alt").length).toBe(0);
    const btn = screen.getByRole("button", { name: /background animation/i });
    fireEvent.click(btn);
    await waitFor(() => {
      expect(document.querySelector(".identicon-field")?.classList.contains("is-paused")).toBe(true);
    });
    expect(document.body.classList.contains("motion-paused")).toBe(true);
    fireEvent.click(btn);
    await waitFor(() => {
      expect(document.querySelector(".identicon-field")?.classList.contains("is-paused")).toBe(false);
    });
    expect(document.body.classList.contains("motion-paused")).toBe(false);
  });

  it("does not leave stale body pause class after provider unmount", async () => {
    const { unmount } = render(
      <MotionProvider>
        <IdenticonField />
      </MotionProvider>,
    );
    fireEvent.click(screen.getByRole("button", { name: /background animation/i }));
    await waitFor(() => expect(document.body.classList.contains("motion-paused")).toBe(true));
    unmount();
    await waitFor(() => expect(document.body.classList.contains("motion-paused")).toBe(false));
  });
});

describe("SearchBox correctness", () => {
  const fetchMock = vi.fn();

  beforeEach(() => {
    fetchMock.mockReset();
    vi.stubGlobal("fetch", fetchMock);
  });
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  function LocationProbe() {
    const location = useLocation();
    return <div data-testid="loc">{location.pathname}</div>;
  }

  function renderSearch() {
    return render(
      <MemoryRouter initialEntries={["/"]}>
        <LocationProbe />
        <Routes>
          <Route path="*" element={<Layout />} />
        </Routes>
      </MemoryRouter>,
    );
  }

  it("ignores out-of-order responses (stale result must not win)", async () => {
    const first = deferred<Response>();
    const second = deferred<Response>();
    fetchMock
      .mockImplementationOnce(() => first.promise)
      .mockImplementationOnce(() => second.promise);

    renderSearch();
    const input = screen.getByLabelText(/search tracked repositories/i);
    fireEvent.change(input, { target: { value: "alpha" } });
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
    fireEvent.change(input, { target: { value: "beta-query" } });
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));

    // Resolve newest first, then stale first request.
    await act(async () => {
      second.resolve(
        new Response(
          JSON.stringify({ repositories: [{ full_name: "fresh/beta", id: 2, stars: 2 }] }),
          { status: 200, headers: { "content-type": "application/json" } },
        ),
      );
    });
    await act(async () => {
      first.resolve(
        new Response(
          JSON.stringify({ repositories: [{ full_name: "stale/alpha", id: 1, stars: 1 }] }),
          { status: 200, headers: { "content-type": "application/json" } },
        ),
      );
    });

    await waitFor(() => expect(screen.getByText("fresh/beta")).toBeTruthy());
    expect(screen.queryByText("stale/alpha")).toBeNull();
  });

  it("clear during pending request does not reopen popup when stale response lands", async () => {
    const first = deferred<Response>();
    fetchMock.mockImplementationOnce(() => first.promise);

    renderSearch();
    const input = screen.getByLabelText(/search tracked repositories/i);
    fireEvent.change(input, { target: { value: "pend" } });
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
    fireEvent.click(screen.getByRole("button", { name: /clear search/i }));
    expect((input as HTMLInputElement).value).toBe("");

    await act(async () => {
      first.resolve(
        new Response(
          JSON.stringify({ repositories: [{ full_name: "ghost/late", id: 3, stars: 3 }] }),
          { status: 200, headers: { "content-type": "application/json" } },
        ),
      );
    });

    const popup = document.getElementById("global-search-results");
    expect(popup?.hidden).toBe(true);
    expect(screen.queryByText("ghost/late")).toBeNull();
  });

  it("debounces and only fetches after the delay", async () => {
    fetchMock.mockResolvedValue(
      new Response(JSON.stringify({ repositories: [] }), {
        status: 200,
        headers: { "content-type": "application/json" },
      }),
    );
    renderSearch();
    const input = screen.getByLabelText(/search tracked repositories/i);
    fireEvent.change(input, { target: { value: "de" } });
    fireEvent.change(input, { target: { value: "deb" } });
    fireEvent.change(input, { target: { value: "debounce" } });
    expect(fetchMock).not.toHaveBeenCalled();
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1), { timeout: 1000 });
    expect(String(fetchMock.mock.calls[0]?.[0] ?? "")).toContain("debounce");
  });

  it("aborts the active request on unmount", async () => {
    const first = deferred<Response>();
    let signal: AbortSignal | undefined;
    fetchMock.mockImplementationOnce((_url: string, init?: RequestInit) => {
      signal = init?.signal ?? undefined;
      return first.promise;
    });
    const { unmount } = renderSearch();
    const input = screen.getByLabelText(/search tracked repositories/i);
    fireEvent.change(input, { target: { value: "unmount-me" } });
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
    unmount();
    expect(Boolean(signal?.aborted)).toBe(true);
    await act(async () => {
      first.reject(new DOMException("Aborted", "AbortError"));
    });
  });

  it("Enter does not navigate to a stale first item", async () => {
    const first = deferred<Response>();
    const second = deferred<Response>();
    fetchMock
      .mockImplementationOnce(() => first.promise)
      .mockImplementationOnce(() => second.promise);
    renderSearch();
    const input = screen.getByLabelText(/search tracked repositories/i);
    fireEvent.change(input, { target: { value: "stale-q" } });
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
    fireEvent.change(input, { target: { value: "fresh-q" } });
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));

    // Stale resolves with an item; query is already "fresh-q" — Enter must not use it.
    await act(async () => {
      first.resolve(
        new Response(
          JSON.stringify({ repositories: [{ full_name: "stale/only", id: 1, stars: 1 }] }),
          { status: 200, headers: { "content-type": "application/json" } },
        ),
      );
    });
    fireEvent.keyDown(input, { key: "Enter" });
    expect(screen.getByTestId("loc").textContent).not.toContain("stale/only");

    await act(async () => {
      second.resolve(
        new Response(
          JSON.stringify({ repositories: [{ full_name: "fresh/only", id: 2, stars: 2 }] }),
          { status: 200, headers: { "content-type": "application/json" } },
        ),
      );
    });
    await waitFor(() => expect(screen.getByText("fresh/only")).toBeTruthy());
    fireEvent.keyDown(input, { key: "Enter" });
    await waitFor(() => expect(screen.getByTestId("loc").textContent).toContain("fresh/only"));
  });
});
