import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { App } from "../../App";
import facts from "../../../../src/github_radar/api/routes/wrapped2026.json";
import { api } from "../../lib/api";

vi.mock("../../lib/api", async (original) => ({ ...await original<typeof import("../../lib/api")>(), api: vi.fn() }));

const originalScroll = Element.prototype.scrollIntoView;
beforeEach(() => {
  localStorage.setItem("radar.language","en");
  Element.prototype.scrollIntoView = vi.fn();
  vi.stubGlobal("matchMedia", () => Object.assign(new EventTarget(), { matches: false }));
  vi.stubGlobal("fetch",vi.fn(() => { throw Error("No fetch expected"); }));
  vi.mocked(api).mockImplementation(async path => {
    if (path === "/capabilities") return { catalog: "r14" };
    if (path === "/catalog/report?wrapped=true&rev=" + facts.catalogRevision) {
      return { revision: facts.catalogRevision, wrapped: facts };
    }
    throw Error("Unexpected API " + path);
  });
});
afterEach(() => {
  localStorage.removeItem("radar.language");
  if (originalScroll) Element.prototype.scrollIntoView = originalScroll;
  else Reflect.deleteProperty(Element.prototype,"scrollIntoView");
  vi.unstubAllGlobals();
  vi.resetAllMocks();
});

function open(path:string) {
  return render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>);
}

it("keeps the original cover with the catalog disabled", async () => {
  vi.mocked(api).mockResolvedValueOnce({mode: "public"});
  const view = open("/2026");
  await screen.findByRole("button", {name: /Start the story/}, {timeout: 4000});
  expect(view.container.querySelector(".w26-slide")).toHaveAttribute("id", "start");
  expect(api).toHaveBeenCalledTimes(1);
});

it("withholds the new report when the server rejects the edition", async () => {
  vi.mocked(api).mockResolvedValueOnce({catalog: "r14"}).mockRejectedValueOnce(Error("withdrawn"));
  const view = open("/wrapped/2026/report");
  expect(await screen.findByRole("alert")).toHaveTextContent(/temporarily unavailable/);
  expect(view.container.querySelector(".yr26")).toBeNull();
  expect(screen.getByRole("link")).toHaveAttribute("href", "/wrapped/2026/start");
});

it("keeps the explicit archive reachable if capability discovery fails", async () => {
  vi.mocked(api).mockRejectedValue(Error("offline"));
  const view = open("/wrapped/2026");
  expect(await screen.findByRole("alert")).toBeTruthy();
  fireEvent.click(screen.getByRole("link"));
  expect(view.container.querySelector("#start")).toBeTruthy();
  expect(view.container.querySelector(".yr26")).toBeNull();
});

it.each([undefined, facts.finds.slice(0,3)])("withholds the edition when a previous server lacks the full set of finds", async finds => {
  vi.mocked(api).mockResolvedValueOnce({catalog:"r14"}).mockResolvedValueOnce({
    revision:facts.catalogRevision, wrapped:{...facts, finds},
  });
  const view=open("/wrapped/2026/oddities");
  expect(await screen.findByRole("alert")).toHaveTextContent(/temporarily unavailable/);
  expect(view.container.querySelector(".yr26")).toBeNull();
});

it("removes a previously visible story when its revision changes", async () => {
  const view = open("/wrapped/2026/roles");
  await screen.findByText("37.53%", { selector: "b" });
  vi.mocked(api).mockResolvedValueOnce({ revision: "other", wrapped: facts });
  fireEvent.keyDown(window, { key: "ArrowRight" });
  expect(await screen.findByRole("alert")).toBeTruthy();
  expect(view.container.querySelector(".yr26")).toBeNull();
});

it("keeps the existing layered illustration and renders the 20 rank selections", async () => {
  const view=open("/2026");
  const button=await screen.findByRole("button",{name:/Start the story/});
  expect(view.container.querySelectorAll(".w26-cat > path")).toHaveLength(6);
  expect(view.container.querySelectorAll(".w26-spark")).toHaveLength(7);
  fireEvent.click(button);
  expect(await screen.findByText("morluto/rea ↗")).toBeTruthy();
  fireEvent.click(screen.getByRole("button",{name:"#17 Panniantong/Agent-Reach"}));
  expect(screen.getByText("Panniantong/Agent-Reach ↗")).toBeTruthy();
  expect(fetch).not.toHaveBeenCalled();
});
it("changes the population and keeps the selected group on language changes", async () => {
  const view=open("/wrapped/2026/roles");
  expect(await screen.findByText("37.53%",{selector:"b"})).toBeTruthy();
  fireEvent.click(screen.getByRole("button",{name:"Top 2026"}));
  expect(screen.getByText("55.94%",{selector:"b"})).toBeTruthy();
  fireEvent.click(screen.getByRole("button",{name:"Русский"}));
  expect(screen.getByText("55,94%",{selector:"b"})).toBeTruthy();
  expect(view.container.querySelectorAll(".yr-waffle rect")).toHaveLength(400);
  expect(fetch).not.toHaveBeenCalled();
});
it("shows the small learning intersection with a working filter", async () => {
  const view=open("/wrapped/2026/rare");
  await screen.findByRole("heading",{name:"What would you miss in the Top list alone?"});
  expect(view.container.querySelectorAll(".yr-pages i")).toHaveLength(160);
  expect(view.container.querySelectorAll(".yr-pages i.lit")).toHaveLength(7);
  expect(view.container.querySelector('a[href*="right=learning&automatic=true"]')).toBeTruthy();
});
it("renders 13 chapters, 3 fact slides and all answers without scoring the report", async () => {
  const view=open("/wrapped/2026/report");
  expect(await screen.findByText("92,280 ★")).toBeTruthy();
  expect(view.container.querySelectorAll(".w26-slide")).toHaveLength(13);
  expect(view.container.querySelectorAll(".yr-pick.yr-win")).toHaveLength(3);
  const entries=view.container.querySelectorAll(".yr-static-find");
  expect(entries).toHaveLength(5);
  entries.forEach((entry,i)=>{
    expect(entry.querySelector("p")?.textContent).toBe(facts.finds[i]!.en[2]);
    expect(entry.querySelector("a")).toHaveAttribute("href","https://github.com/"+facts.finds[i]!.name);
  });
  expect(view.container.querySelectorAll(".yr-finds button")).toHaveLength(0);
  expect(view.container.querySelectorAll("button.yr-pick")).toHaveLength(0);
  expect(view.container.querySelector(".yr-result")).toBeNull();
  expect(view.container.querySelectorAll(".w26-start .w26-cat")).toHaveLength(1);
  expect(screen.getAllByText(/Did you know/)).toHaveLength(3);
  expect(view.container.querySelector('a[href="/wrapped/2026/report/start"]')).toBeTruthy();
  expect(fetch).not.toHaveBeenCalled();
});
it("preserves the sample identities and the twenty rankings", () => {
  const {a,b,both,all}=facts.groups;
  expect(a.total+b.total-both.total).toBe(all.total);
  expect(all.primary+all.extra+all.unspecified).toBe(all.ai);
  expect(facts.leaders.filter(v=>v.role==="primary")).toHaveLength(18);
  expect(facts.leaders.filter(v=>v.role==="auxiliary")).toHaveLength(2);
  expect(facts.leaders[13]?.name).toBe("JuliusBrussee/caveman");
  expect(facts.finds.map(v=>v.name)).toEqual([
    "taigrr/spank","resumex/doom-over-dns","kammt/MemeAssembly","arman-bd/guppylm","Chingyim/Clack-Clack",
  ]);
  expect(facts.areas).toHaveLength(28);
});
it("keeps the first choice after a language switch and does not send answers", async () => {
  const view=open("/wrapped/2026/hundred");
  const pick=await screen.findByRole("button",{name:"21"});
  expect(view.container.querySelector(".yr-reply")).toBeNull();
  fireEvent.click(pick);
  expect(view.container.querySelector(".yr-reply")?.textContent).toContain("21 out of 100 is the Radar figure");
  fireEvent.click(screen.getByRole("button",{name:/^56/}));
  expect(view.container.querySelector(".yr-picked")?.textContent).toContain("21");
  fireEvent.click(screen.getByRole("button",{name:"Русский"}));
  expect(view.container.querySelector(".yr-picked")?.textContent).toContain("Твой ответ");
  expect(view.container.querySelector(".yr-win")?.textContent).toContain("56");
  expect(fetch).not.toHaveBeenCalled();
});
it("compares the two fields and reveals both lists only after a choice", async () => {
  const view=open("/wrapped/2026/versus");
  const pick=await screen.findByRole("button",{name:/^Video/});
  expect(view.container.querySelector(".yr-reply")).toBeNull();
  fireEvent.click(pick);
  expect(view.container.querySelector(".yr-win")?.textContent).toContain("272");
  expect(view.container.querySelector(".yr-reply")?.textContent).toContain("354 games and 54 video projects");
  expect(fetch).not.toHaveBeenCalled();
});
it("offers the first skipped question on the last page", async () => {
  open("/wrapped/2026/card");
  fireEvent.click(await screen.findByRole("button",{name:/^Play →/}));
  expect(await screen.findByRole("button",{name:"74"})).toBeTruthy();
  expect(fetch).not.toHaveBeenCalled();
});
it("returns to the skipped question and replays only the quiz, keeping the selected find", async () => {
  const view=open("/wrapped/2026/hundred");
  const click=(name:RegExp)=>fireEvent.click(screen.getByRole("button",{name}));
  fireEvent.click(await screen.findByRole("button",{name:"56"}));
  click(/^Games or video$/);
  click(/^Skip/);
  expect(view.container.querySelector("#rare")).toBeTruthy();
  click(/^Guess the stars$/);
  click(/^Prompt/);
  click(/^Continue/);
  click(/doom-over-dns/);
  fireEvent.keyDown(window,{key:"End"});
  expect(screen.getByText("Answered 2 of 3")).toBeTruthy();
  click(/^Next unanswered question/);
  click(/^Video/);
  fireEvent.keyDown(window,{key:"End"});
  expect(screen.getByText("Correct answers 3 of 3")).toBeTruthy();
  click(/^Play again/);
  expect(screen.getByRole("button",{name:"56"})).toHaveAttribute("aria-pressed","false");
  click(/^Five odd finds$/);
  expect(screen.getByRole("button",{name:/doom-over-dns/})).toHaveAttribute("aria-pressed","true");
  fireEvent.keyDown(window,{key:"End"});
  expect(screen.getByText("Answered 0 of 3")).toBeTruthy();
  expect(fetch).not.toHaveBeenCalled();
});
it("compares missing primary languages and Go in a single population", async () => {
  const view=open("/wrapped/2026/surprise");
  await screen.findByText("No primary language",{selector:".yr-bar span"});
  const comparison=view.container.querySelector(".yr-comparison");
  expect(comparison?.textContent).toContain("345");
  expect(comparison?.textContent).toContain("250");
  expect(view.container.querySelector('a[href="https://github.com/multica-ai/andrej-karpathy-skills"]')).toBeTruthy();
});
it("switches between odd finds and preserves the choice across languages", async () => {
  const view=open("/wrapped/2026/oddities");
  await screen.findByRole("heading",{name:"A MacBook that feels pain"});
  expect(view.container.querySelectorAll(".yr-finds button")).toHaveLength(5);
  fireEvent.click(screen.getByRole("button",{name:/doom-over-dns/}));
  expect(view.container.querySelector(".yr-source")?.getAttribute("href")).toBe("https://github.com/resumex/doom-over-dns");
  fireEvent.click(screen.getByRole("button",{name:/MemeAssembly/}));
  expect(view.container.querySelector(".yr-sourceline small")?.textContent).toBe("Radar #123");
  expect(view.container.querySelector(".yr-source")?.getAttribute("href")).toBe("https://github.com/kammt/MemeAssembly");
  fireEvent.click(screen.getByRole("button",{name:/guppylm/}));
  expect(view.container.querySelector(".yr-sourceline small")?.textContent).toBe("Top #1,168");
  fireEvent.click(screen.getByRole("button",{name:/Clack-Clack/}));
  expect(view.container.querySelector(".yr-sourceline small")?.textContent).toBe("Top #4,067 · Radar #4,222");
  fireEvent.click(screen.getByRole("button",{name:"Русский"}));
  expect(screen.getByRole("heading",{name:"Днём кодер, ночью диджей"})).toBeTruthy();
  expect(screen.getByRole("group",{name:"Пять странных находок"})).toBeTruthy();
  expect(screen.getByRole("button",{name:/Clack-Clack/,pressed:true})).toBeTruthy();
  expect(view.container.querySelectorAll(".yr-finds [aria-pressed=true]")).toHaveLength(1);
  expect(view.container.querySelector(".yr-source")?.getAttribute("href")).toBe("https://github.com/Chingyim/Clack-Clack");
  expect(fetch).not.toHaveBeenCalled();
});
