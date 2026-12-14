import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import fixtures from "./fixtures.json";
import { analyze, loginPattern, names, types, type Profile } from "./metrics";
import { overlap } from "./overlap";
import { layers } from "./icons";
import Personal from "./Personal";
import { assess, highlights, type Reading } from "./snapshots";

it.each(types)("explains %s with three measured indicators independently of the login", (kind) => {
  const sample = fixtures[kind];
  expect(sample.synthetic).toBe(true);
  const facts = assess({ ...sample, login: "irrelevant" });
  expect(facts.kind).toBe(kind);
  expect(facts.confidence).toBe("high");
  for (const ru of [true, false]) {
    expect(highlights(sample, facts, ru)).toHaveLength(3);
    expect(
      highlights(sample, facts, ru)
        .map(([, value]) => value)
        .every(Number.isFinite),
    ).toBe(true);
  }
  expect(new Set(types.map((t) => layers(t)[0]!.d)).size).toBe(6);
});

it("keeps calendar, public counts and hidden events separate", () => {
  const f = analyze(fixtures.builder);
  expect(f.actions).toBe(424);
  expect(f.stats?.commits).toBe(353);
  expect(f.stats?.restricted).toBe(22);
  expect(f.current).toMatchObject({ total: 446, active: 155, longest: 8, best: 7, peak: 45 });
  expect(f.previous?.total).toBe(279);
  expect(f.delta).toBe(167);
  expect(f.percent).toBeCloseTo((100 * 167) / 279, 6);
  expect(f.leader).toMatchObject({ name: "demo-lab/kiln", commits: 167 });
  expect(f.languages).toEqual([
    ["Rust", 2],
    ["TypeScript", 1],
  ]);
  expect(
    assess({ ...fixtures.builder, current: { ...fixtures.builder.current, restricted: 999 } }).kind,
  ).toBe("builder");
});

it("separates a 0 baseline, no prior account and missing evidence", () => {
  expect(analyze(fixtures["new-wave"])).toMatchObject({
    current: { offset: 216 },
    previous: null,
    percent: null,
    delta: null,
  });
  expect(analyze(fixtures.zero)).toMatchObject({
    previous: { total: 0, best: null },
    percent: null,
    delta: 79,
  });
  expect(assess(fixtures.partial)).toMatchObject({
    kind: "builder",
    confidence: "medium",
    full: false,
    complete: false,
    leader: undefined,
    previous: null,
    delta: null,
  });
  expect(assess(fixtures.quiet)).toMatchObject({ kind: null, confidence: "insufficient" });
  const p: Profile = structuredClone(fixtures.builder);
  p.createdAt = "2025-03-01T22:00:00Z";
  expect(analyze(p).delta).toBeNull();
  p.current!.days[105] = null;
  expect(assess(p)).toMatchObject({ current: null, kind: "builder", confidence: "medium", delta: null });
  p.current = null;
  expect(assess(p)).toMatchObject({ current: null, kind: null, actions: null });
});

it("keeps leader checks strict, breaks project ties by ID and archetype ties in v1 order", () => {
  const p: Profile = structuredClone(fixtures.builder);
  p.projects![0]!.commits = 112;
  p.current!.commits = 298;
  p.projects!.reverse();
  expect(analyze(p)).toMatchObject({ tie: true, leader: { id: 900 } });
  p.current!.reviews = 300;
  p.current!.issues = 361;
  expect(assess(p).kind).toBe("keeper");
  p.current!.reviews = 299;
  expect(assess(p).kind).toBe("connector");
  p.projects![1]!.language = null;
  expect(assess(p)).toMatchObject({ kind: "connector", confidence: "medium", full: false });
  p.projects!.pop();
  expect(analyze(p).leader).toBeUndefined();
  p.projects = null;
  expect(analyze(p).complete).toBe(false);
});

it("matches only stable IDs, keeps ownership separate and gives evidence for every recommendation", () => {
  const p: Profile = structuredClone(fixtures.builder);
  const linked = overlap(p);
  expect(linked.projects).toHaveLength(4);
  expect(linked.exact).toMatchObject([
    { id: 1157361127, name: "microsoft/pg_durable", owned: true, commit: false },
  ]);
  expect(linked.suggestions).toHaveLength(5);
  for (const r of linked.suggestions) {
    expect(r.common.length).toBeGreaterThan(0);
    expect(linked.projects.some((x) => x.id === r.id)).toBe(false);
  }
  p.owned![1]!.id = 987;
  expect(overlap(p).exact).toHaveLength(0);
  expect(overlap({ ...p, projects: null, owned: null })).toMatchObject({
    exact: [],
    suggestions: [],
    directions: [],
  });
});

afterEach(() => {
  vi.unstubAllGlobals();
});

it("rejects unknown handles and never signs a demo with the typed username", async () => {
  const fetcher = vi
    .fn()
    .mockResolvedValue(new Response(JSON.stringify({ error: "missing_user" }), { status: 404 }));
  vi.stubGlobal("fetch", fetcher);
  const open = vi.fn();
  render(<Personal ru onLaunch={open} />);
  const login = screen.getByRole("textbox");
  fireEvent.change(login, { target: { value: "-wrong" } });
  const go = screen.getByRole("button", { name: /Смотреть/ });
  fireEvent.click(go);
  expect(screen.getByRole("alert")).toBeInTheDocument();
  expect(open).not.toHaveBeenCalled();
  expect(fetcher).not.toHaveBeenCalled();
  expect(loginPattern.test("a".repeat(40))).toBe(false);
  fireEvent.click(screen.getByRole("button", { name: "Keeper" }));
  fireEvent.change(login, { target: { value: "@sample-name" } });
  fireEvent.click(go);
  expect(await screen.findByText("Публичный профиль не найден.")).toBeInTheDocument();
  expect(open).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Keeper" }));
  expect(login).toHaveValue("");
  fireEvent.click(go);
  expect(open).toHaveBeenCalledWith("sample", "keeper");
});

it("labels synthetic exports, changes dimensions, and marks preliminary results on exports", () => {
  const slide = (sample: string) => (
    <MemoryRouter>
      <Personal sample={sample} ru={false} index={3} />
    </MemoryRouter>
  );
  const { rerender } = render(slide("connector"));
  const card = screen.getByRole("img", { name: "Synthetic card " + names.connector });
  expect(within(card).getByText("01.01 – 12.12.2026 UTC")).toBeInTheDocument();
  expect(within(card).getByText("SYNTHETIC EXAMPLE")).toBeInTheDocument();
  expect(card).toHaveAttribute("height", "1080");
  fireEvent.click(screen.getByText("9:16"));
  expect(card).toHaveAttribute("height", "1920");
  rerender(slide("new-wave"));
  expect(screen.getByText("05.08 – 12.12.2026 UTC")).toBeInTheDocument();
  rerender(slide("partial"));
  expect(screen.getByText("Tentative archetype")).toBeInTheDocument();
  expect(screen.getByText("Tentative · Medium confidence")).toBeInTheDocument();
  expect(screen.getByText("SVG ↓")).toBeInTheDocument();
  rerender(slide("quiet"));
  expect(screen.getByText("Your rhythm")).toBeInTheDocument();
  expect(screen.getByRole("img", { name: "Synthetic card My year" })).toHaveTextContent("Observed activity");
  expect(screen.queryByText("Unclassified")).toBeNull();
});

it("rejects ambiguous direct links and never falls back to synthetic counts for missing profiles", () => {
  for (const sample of [undefined, "builder"]) {
    const { unmount } = render(
      <MemoryRouter>
        <Personal profile="not-in-the-test-set" sample={sample} ru index={3} />
      </MemoryRouter>,
    );
    expect(screen.getByRole("link")).toHaveTextContent("Нет данных");
    expect(screen.queryByRole("img")).toBeNull();
    unmount();
  }
});

it("requires verification metadata and keeps unavailable calendars off cards", () => {
  const mock: Reading = { ...fixtures.builder, synthetic: false };
  expect(assess(mock).kind).toBeNull();
  expect(highlights(mock, assess(mock), false)).toEqual([]);
  mock.verification = { checked: true, issues: [], recovered: 0, truncated: 0 };
  expect(assess(mock).kind).toBe("builder");
  mock.verification.checked = false;
  expect(assess(mock).leader).toBeUndefined();
  expect(assess(mock).confidence).toBe("medium");
  expect(highlights(mock, assess(mock), false).map((pair) => pair[1])).toEqual([353, 424, 155]);
  mock.current = null;
  expect(highlights(mock, assess(mock), false)).toEqual([]);
  mock.verification.confirmed = { commits: 12, pulls: 1, issues: 0, restricted: 88, totalRepos: 3 };
  expect(highlights(mock, assess(mock), false)).toEqual([
    ["Commits", 12],
    ["Pull requests", 1],
    ["Issues", 0],
  ]);
  expect(assess(mock).delta).toBeNull();
  mock.problem = "timeout";
  expect(highlights(mock, assess(mock), false)).toEqual([]);
});

it("keeps independently verified concentration when an action count is missing", () => {
  const p: Reading = structuredClone(fixtures.specialist);
  expect(assess(p)).toMatchObject({ kind: "specialist", secondary: "builder" });
  p.current!.pulls = null;
  expect(assess(p)).toMatchObject({
    kind: "specialist",
    confidence: "medium",
    secondary: null,
    actions: null,
  });
  expect(assess(p).current?.active).toBeGreaterThan(0);
  render(
    <MemoryRouter>
      <Personal sample="specialist" ru={false} index={3} />
    </MemoryRouter>,
  );
  expect(screen.getByText("Also qualifies · Builder")).toBeInTheDocument();
});

it("accepts only a matched, non-synthetic result, on explicit submission", async () => {
  const profile = {
    ...fixtures.builder,
    synthetic: false,
    verification: { checked: true, issues: [], truncated: 0, recovered: 0 },
  };
  const fetcher = vi
    .fn()
    .mockResolvedValueOnce(Response.json({ ...profile, login: "wrong" }))
    .mockResolvedValueOnce(Response.json({ ...profile, synthetic: true }))
    .mockResolvedValueOnce(Response.json(profile));
  vi.stubGlobal("fetch", fetcher);
  const open = vi.fn();
  render(<Personal ru={false} onLaunch={open} />);
  const input = screen.getByRole("textbox");
  fireEvent.change(input, { target: { value: "@Demo-builder" } });
  const go = screen.getByRole("button", { name: /View/ });
  expect(fetcher).not.toHaveBeenCalled();
  for (let i = 0; i < 2; i++) {
    fireEvent.click(go);
    await screen.findByRole("alert");
    expect(open).not.toHaveBeenCalled();
  }
  fireEvent.click(go);
  await waitFor(() => expect(open).toHaveBeenCalledWith("profile", profile.login, profile));
  expect(fetcher).toHaveBeenLastCalledWith(
    "/api/wrapped/personal",
    expect.objectContaining({
      method: "POST",
      credentials: "omit",
      redirect: "error",
      body: '{"login":"Demo-builder"}',
    }),
  );
});

it.each([429, 503])("keeps samples available during %i", async (status) => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json({ error: "busy" }, { status })));
  const open = vi.fn();
  render(<Personal ru={false} onLaunch={open} />);
  fireEvent.change(screen.getByRole("textbox"), { target: { value: "demo-builder" } });
  fireEvent.click(screen.getByRole("button", { name: /View/ }));
  await screen.findByRole("alert");
  fireEvent.click(screen.getByRole("button", { name: "Builder" }));
  fireEvent.click(screen.getByRole("button", { name: /View/ }));
  expect(open).toHaveBeenCalledWith("sample", "builder");
});

it("retains a strong match when one project has no primary language", () => {
  const p: Reading = structuredClone(fixtures.explorer);
  p.projects![0]!.language = null;
  const f = assess(p);
  expect(f).toMatchObject({
    kind: "explorer",
    secondary: "builder",
    full: false,
    confidence: "medium",
    coverage: {
      calendar: { seen: 346, total: 346, full: true },
      events: { seen: 4, total: 4, full: true },
      projects: { seen: 5, total: 5, full: true },
      languages: { seen: 4, total: 5, full: false },
    },
  });
  p.projects!.pop();
  expect(assess(p)).toMatchObject({
    full: false,
    complete: false,
    leader: undefined,
    scores: { specialist: 0 },
    coverage: { projects: { seen: 4, total: 5 } },
  });
});

it("uses lower confidence with missing denominators and never fabricates absent totals", () => {
  const p: Reading = structuredClone(fixtures.builder);
  p.current!.reviews = null;
  p.current!.days = [];
  p.projects = null;
  p.current!.totalRepos = null;
  const f = assess(p);
  expect(f).toMatchObject({
    kind: "builder",
    scores: { builder: 3, connector: 2 },
    confidence: "low",
    full: false,
    actions: null,
    current: null,
    coverage: {
      events: { seen: 3, total: 4 },
      calendar: { seen: null, total: 346 },
      projects: { seen: null, total: null },
      languages: { seen: null, total: null },
    },
  });
  expect(highlights(p, f, false)).toEqual([
    ["Commits", 353],
    ["Pull requests", 41],
    ["Issues", 12],
  ]);
  p.current!.commits = null;
  p.current!.issues = null;
  expect(assess(p)).toMatchObject({ kind: "connector", confidence: "low", scores: { connector: 3 } });
  p.current!.pulls = null;
  expect(assess(p)).toMatchObject({ kind: null, confidence: "insufficient" });
  expect(highlights(p, assess(p), false)).toEqual([]);
});

it("keeps the previous period and restricted events out of confidence", () => {
  const p: Reading = {
    ...structuredClone(fixtures["new-wave"]),
    synthetic: false,
    previous: null,
    verification: {
      checked: true,
      repositories: true,
      issues: ["2025_split_calendar"],
      recovered: 1,
      truncated: 1,
    },
  };
  expect(assess(p)).toMatchObject({
    confidence: "high",
    coverage: { calendar: { seen: 130, total: 130, full: true } },
  });
  const zero: Reading = structuredClone(fixtures.quiet);
  zero.current!.restricted = 12000;
  expect(assess(zero)).toMatchObject({ known: 3, kind: null, confidence: "insufficient" });
});

it("can use distinct commit projects as a lower bound without inventing a missing action count", () => {
  const p: Reading = structuredClone(fixtures.explorer);
  p.current!.commits = p.current!.reviews = p.current!.pulls = p.current!.issues = null;
  const rows = p.projects!;
  p.projects = [...rows, ...rows.map((r) => ({ ...r, id: r.id + 5000 }))];
  p.current!.totalRepos = 10;
  const f = assess(p);
  expect(f).toMatchObject({
    kind: "explorer",
    confidence: "low",
    leader: undefined,
    actions: null,
    commits: null,
    coverage: { events: { seen: 0, total: 4 } },
  });
  expect(highlights(p, f, false).map(([label]) => label)).toEqual([
    "Visible repos",
    "Repo languages",
    "Active days",
  ]);
  p.projects[0]!.id = p.projects[1]!.id;
  expect(assess(p)).toMatchObject({ kind: null, projects: null, scores: { explorer: 0 } });
});

it("distinguishes weak mixed evidence from a sparse account", () => {
  const p: Reading = structuredClone(fixtures.builder);
  Object.assign(p.current!, { commits: 8, issues: 4, pulls: 2, reviews: 6 });
  p.projects = null;
  expect(assess(p)).toMatchObject({ kind: null, confidence: "low", enough: true });
  p.current!.commits = 5;
  p.current!.reviews = 0;
  p.current!.days.fill(0);
  expect(assess(p)).toMatchObject({ kind: null, confidence: "insufficient", enough: false });
});
