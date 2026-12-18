import { expect, it } from "vitest";
import { wrappedRoute, root } from "./paths";
import { annual } from "./annual/contents";

it("keeps all new chapter URLs reversible in both views", () => {
  for (const [i, [slug]] of annual.entries()) for (const report of [false, true]) {
    const url = root + (report ? "/report" : "") + (i ? "/" + slug : "");
    const current = wrappedRoute(new URL(url, "https://example.test"), true);
    expect(current.current).toBe(true);
    expect(current.active).toBe(i);
    expect(current.path(current.active)).toBe(url);
  }
});
it("keeps every archive and personal slug", () => {
  for (const path of ["/start", "/depth", "/report/start", "/report/attention", "/personal", "/u/one/compare", "/demo/keeper"]) {
    const before = wrappedRoute(new URL(root + path, "https://example.test"), true);
    expect(before.current).toBe(false);
    expect(before.path(before.active)).toBe(root + path);
  }
});
it("resolves legacy chapter hashes while enabling /2026 for the new story", () => {
  const clean = wrappedRoute(new URL("/2026", "https://example.test"), true);
  expect(clean.current).toBe(true);
  const old = wrappedRoute(new URL("/2026?mode=report#pairs", "https://example.test"), true);
  expect(old.path(old.active)).toBe(root + "/report/pairs");
});

it.each([
  ["/2026#start", ""],
  ["/2026?mode=report#pairs", "/report/pairs"],
  ["/2026?mode=personal&sample=keeper#archetype", "/demo/keeper/archetype"],
  ["/2026?mode=personal&profile=one-two#compare", "/u/one-two/compare"],
  ["/2026?mode=personal&profile=foo&sample=builder", "/personal"],
  ["/2026?mode=personal&profile=foo&profile=bar#year", "/personal"],
  [root + "/u/bad--login", "/personal"],
  [root + "/u/%2F", "/personal"],
  [root + "/demo/fake", "/personal"],
  [root + "/u/test/archetype/", "/u/test/archetype"],
  [root + "/u/test/year", "/u/test"],
  [root + "/report", "/report"],
  [root + "/calendar", "/calendar"],
])("canonicalizes %s without mixing profiles and demos", (from, expected) => {
  const route = wrappedRoute(new URL(from, "https://example.test"));
  expect(route.path(route.active)).toBe(root + expected);
});
