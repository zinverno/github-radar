import { expect, it } from "vitest";
import { wrappedRoute, root } from "./paths";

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
