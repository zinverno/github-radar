import { useI18n, LanguageContext, useLanguagePreference, type Language } from "../lib/language";
import { useLayoutEffect, useRef } from "react";
import { NavLink, Outlet, Link, useLocation, useNavigationType } from "react-router-dom";
import { IdenticonField, Logo, Mark } from "./IdenticonField";
import { CatalogSearch } from "./CatalogSearch";
import { Loading, ErrorState } from "./basic";
import { MotionProvider } from "./MotionContext";
import { api } from "../lib/api";
import { DeploymentContext, CatalogEnabled, CatalogOnly } from "../lib/deployment";
import { useAsync } from "../lib/useAsync";
import license from "../brand/Geist-OFL.txt?raw";

const groups = [
  ["Explore", [
    ["/", "Discover", "discover"], ["/repositories", "Projects", "projects"],
    ["/topics", "Topics", "topics"], ["/ecosystem", "Map", "map"],
  ]],
  ["Evidence", [["/developers", "Developers", "developers"], ["/bridges", "Bridges", "bridges"]]],
  ["Local only", [["/ai", "AI console", null], ["/workspace", "Workspace", null]]],
] as const;

function Main() {
  const location = useLocation();
  const action = useNavigationType();
  const main = useRef<HTMLElement>(null);
  const positions = useRef(new Map<string, { y: number; href: string | null }>());
  const previous = useRef(location.pathname);
  const offset = new URLSearchParams(location.search).get("offset");
  const page = useRef(offset);

  useLayoutEffect(() => {
    const element = main.current!;
    const saved = action === "POP" ? positions.current.get(location.key) : null;
    const editing = document.activeElement instanceof HTMLInputElement;
    const changed = previous.current !== location.pathname || (page.current !== offset && !editing);
    page.current = offset;
    previous.current = location.pathname;
    let observer: MutationObserver | undefined;
    if (changed || saved || location.hash) {
      function restore() {
        if (element.querySelector(".loading, [aria-busy=true]")) return;
        observer?.disconnect();
        const target = location.hash ? document.getElementById(location.hash.slice(1)) :
          saved?.href ? Array.from(element.querySelectorAll("a")).find(a => a.href === saved.href) : null;
        (target ?? element).focus({ preventScroll: true });
        if (target && location.hash) target.scrollIntoView?.();
        else if (window.scrollY !== (saved?.y ?? 0)) window.scrollTo(0, saved?.y ?? 0);
      }
      observer = new MutationObserver(restore);
      observer.observe(element, { childList: true, subtree: true, attributes: true, attributeFilter: ["aria-busy"] });
      restore();
    }
    const positionsMap = positions.current;
    let href: string | null = null;
    const record = (e: Event) => { if (e.target instanceof HTMLAnchorElement) href = e.target.href; };
    element.addEventListener("focusin", record);
    return () => {
      observer?.disconnect();
      element.removeEventListener("focusin", record);
      if (positionsMap.size >= 64) positionsMap.delete(positionsMap.keys().next().value!);
      positionsMap.set(location.key, { y: window.scrollY, href });
    };
  }, [action, location, offset]);
  return <main id="main" ref={main} tabIndex={-1}><Outlet key={location.pathname.startsWith("/workspace/") ? "workspace" : location.pathname} /></main>;
}

export function Layout() {
  const { strings, choose } = useLanguagePreference();
  return <LanguageContext.Provider value={strings}>
    <Shell choose={choose} />
  </LanguageContext.Provider>;
}

function Shell({ choose }: { choose: (next: Language) => void }) {
  const { t, lang, ru } = useI18n();
  const { data, loading, error, reload } = useAsync("capabilities", () => api<{ mode: "local" | "public"; catalog?: string; catalogOnly?: boolean }>("/capabilities"));
  const enabled = data?.catalog === "r14";
  const mode = data?.mode === "local" ? "local" : data?.mode === "public" ? "public" : null;
  const location = useLocation();
  const visible = groups.filter(([label]) => label !== "Local only" || (mode === "local" && !data?.catalogOnly));
  const section = visible.flatMap(([, routes]) => [...routes]).find(([to]) =>
    to === location.pathname || location.pathname.startsWith(to + "/"));
  const sectionName = (title: Parameters<typeof t>[0]) =>
    enabled && title === "Bridges" ? (ru ? "Пересечения" : "Intersections") : t(title);
  return (
    <MotionProvider>
      <a className="skip-link" href="#main">{t("Skip to content")}</a>
      <div className="app-shell">
        <aside className="site-rail" aria-label={t("Sidebar")}>
          <div className="brand"><Logo />
            <Link to="/" aria-label={t("Radar home")}><strong>radar<span>.</span></strong><small>{t("Open source atlas")}</small></Link>
          </div>
          <nav aria-label={t("Primary")}>
            {visible.map(([label, routes]) => (
              <div key={label} className="nav-group">
                <div className="eyebrow">{t(label)}</div>
                {routes.filter(([path]) => !data?.catalogOnly || !["/developers","/topics"].includes(path)).map(([path, title, mask]) => (
                  <NavLink key={path} to={path} end={path === "/"} className="nav-link">
                    {mask && <Mark name={mask} />}{sectionName(title)}
                  </NavLink>
                ))}
                {enabled && label === "Evidence" && (
                  <NavLink className="nav-link" to="/statistics/2026">{ru ? "Статистика" : "Statistics"}</NavLink>
                )}
              </div>
            ))}
          </nav>
          <div className="rail-bottom">
            {mode && <span className="mode">{mode === "public" || data?.catalogOnly ? t("Read-only catalog") : t("Local workspace")}</span>}
            <IdenticonField />
          </div>
        </aside>
        <div className="workspace-shell">
          <header className="site-topbar">
            <div className="crumb"><Link to="/">Radar</Link> / <strong>{location.pathname === "/statistics/2026" ? (ru ? "Статистика" : "Statistics") : sectionName(section?.[1] ?? "Page")}</strong></div>
            {enabled ? <Link to="/repositories">{ru ? "Найти проект" : "Find a project"}</Link> : <CatalogSearch key={location.pathname} />}
            <div className="segmented language" role="group" aria-label={t("Language of the interface")}>
              {(["ru", "en"] as const).map(code =>
                <button key={code} type="button" className="segment" lang={code}
                  aria-label={code === "ru" ? "Русский" : "English"}
                  aria-pressed={lang === code} onClick={() => choose(code)}>
                  {code.toUpperCase()}
                </button>)}
            </div>
          </header>
          {/* Let the shell load first. Parallel cold tabs also need sockets for local assets. */}
          <CatalogEnabled.Provider value={enabled}><DeploymentContext.Provider value={mode}>
            <CatalogOnly.Provider value={data?.catalogOnly === true}>
              {loading ? <main id="main"><Loading label={t("Opening catalog…")} /></main> : error && ["/", "/repositories", "/ecosystem", "/bridges", "/bridges/cross-topic", "/statistics/2026"].includes(location.pathname) ? <main id="main"><ErrorState error={error} onRetry={reload} /></main> : <Main />}
            </CatalogOnly.Provider>
          </DeploymentContext.Provider></CatalogEnabled.Provider>
          <footer className="site-footer">{t("Radar · Observations from tracked projects")}
            <details><summary>{t("Geist font license")}</summary><pre>{license}</pre></details>
          </footer>
        </div>
      </div>
    </MotionProvider>
  );
}
