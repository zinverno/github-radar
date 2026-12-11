import { useEffect, useRef, useState } from "react";
import { NavLink, Outlet, Link, useNavigate, useLocation } from "react-router-dom";

import { IdenticonField } from "./IdenticonField";
import { MotionProvider } from "./MotionContext";
import { api } from "../lib/api";
import { DeploymentContext } from "../lib/deployment";
import { useAsync } from "../lib/useAsync";

type NavItem = { to: string; label: string; group: "Discover" | "Analyze" | "Local only" };

const NAV: NavItem[] = [
  { to: "/", label: "Explore", group: "Discover" },
  { to: "/repositories", label: "Repositories", group: "Discover" },
  { to: "/topics", label: "Topics", group: "Discover" },
  { to: "/developers", label: "Developers", group: "Discover" },
  { to: "/ecosystem", label: "Ecosystem", group: "Analyze" },
  { to: "/bridges", label: "Bridges", group: "Analyze" },
  { to: "/ai", label: "AI console", group: "Local only" },
  { to: "/workspace", label: "Workspace", group: "Local only" },
];

const GROUPS = ["Discover", "Analyze", "Local only"] as const;

function SearchBox() {
  const [q, setQ] = useState("");
  const [open, setOpen] = useState(false);
  const [items, setItems] = useState<Array<{ full_name: string; primary_language?: string | null }>>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const navigate = useNavigate();
  const inputRef = useRef<HTMLInputElement>(null);
  const boxRef = useRef<HTMLDivElement>(null);
  const abortRef = useRef<AbortController | null>(null);
  const requestSeq = useRef(0);
  /** Bumped on every query change / clear / unmount so stale responses are ignored. */
  const generationRef = useRef(0);

  const cancelActive = () => {
    abortRef.current?.abort();
    abortRef.current = null;
  };

  useEffect(() => {
    return () => {
      generationRef.current += 1;
      cancelActive();
    };
  }, []);

  useEffect(() => {
    const generation = ++generationRef.current;
    cancelActive();
    const term = q.trim();
    if (term.length < 2) {
      setItems([]);
      setError(null);
      setLoading(false);
      // Do not force-open popup on clear; only keep it closed.
      setOpen(false);
      return;
    }
    const timer = window.setTimeout(() => {
      if (generation !== generationRef.current) return;
      const ac = new AbortController();
      abortRef.current = ac;
      requestSeq.current += 1;
      setLoading(true);
      setError(null);
      void (async () => {
        try {
          const res = await fetch(`/api/v1/search?q=${encodeURIComponent(term)}&limit=8`, {
            signal: ac.signal,
          });
          if (!res.ok) throw new Error(`search failed (${res.status})`);
          const body = (await res.json()) as {
            repositories?: Array<{ full_name: string; primary_language?: string | null }>;
            items?: Array<{ full_name: string; primary_language?: string | null }>;
          };
          if (generation !== generationRef.current) return;
          setItems(body.repositories ?? body.items ?? []);
          setOpen(true);
          setLoading(false);
        } catch (err) {
          if (generation !== generationRef.current) return;
          if ((err as Error).name === "AbortError") return;
          setError("Search unavailable");
          setItems([]);
          setOpen(true);
          setLoading(false);
        }
      })();
    }, 250);
    return () => window.clearTimeout(timer);
  }, [q]);

  useEffect(() => {
    const onDown = (e: MouseEvent) => {
      if (!boxRef.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", onDown);
    return () => document.removeEventListener("mousedown", onDown);
  }, []);

  return (
    <div className="topsearch" ref={boxRef}>
      <label className="sr-only" htmlFor="global-search">
        Search tracked repositories
      </label>
      <input
        id="global-search"
        ref={inputRef}
        type="search"
        placeholder="Search tracked repositories…"
        value={q}
        onChange={(e) => setQ(e.target.value)}
        onFocus={() => {
          if (q.trim().length >= 2 && (items.length > 0 || error)) setOpen(true);
        }}
        onKeyDown={(e) => {
          if (e.key === "Escape") {
            cancelActive();
            generationRef.current += 1;
            setQ("");
            setItems([]);
            setError(null);
            setLoading(false);
            setOpen(false);
          }
          if (e.key === "Enter") {
            e.preventDefault();
            // Only navigate if the visible result matches the current query generation.
            const first = items[0];
            if (!first || loading || error || q.trim().length < 2) return;
            setOpen(false);
            navigate(`/repositories/${first.full_name}`);
          }
        }}
        aria-expanded={open}
        aria-controls="global-search-results"
        autoComplete="off"
      />
      {q ? (
        <button
          type="button"
          className="topsearch-clear"
          aria-label="Clear search"
          onClick={() => {
            generationRef.current += 1;
            cancelActive();
            setQ("");
            setItems([]);
            setError(null);
            setLoading(false);
            setOpen(false);
            inputRef.current?.focus();
          }}
        >
          ×
        </button>
      ) : null}
      <div id="global-search-results" className="search-popup" role="listbox" hidden={!open}>
        {loading ? <div className="search-note">Searching…</div> : null}
        {error ? <div className="search-note">{error}</div> : null}
        {!loading && !error && items.length === 0 && q.trim().length >= 2 ? (
          <div className="search-note">No tracked repositories match “{q.trim()}”.</div>
        ) : null}
        {items.map((item) => (
          <button
            key={item.full_name}
            type="button"
            role="option"
            onClick={() => {
              setOpen(false);
              navigate(`/repositories/${item.full_name}`);
            }}
          >
            {item.full_name}
            <small>{item.primary_language || "—"} · tracked dataset only</small>
          </button>
        ))}
      </div>
    </div>
  );
}

function SidebarNav({
  mode,
  onNavigate,
}: {
  mode: "local" | "public" | null;
  onNavigate?: () => void;
}) {
  return (
    <nav aria-label="Primary">
      {GROUPS.map((group) => {
        const items = NAV.filter((item) => {
          if (item.group !== "Local only") return true;
          return mode === "local";
        }).filter((item) => item.group === group);
        if (items.length === 0) return null;
        return (
          <div key={group} className="nav-group">
            <div className="nav-group-label" id={`nav-${group.replace(/\s/g, "-")}`}>
              {group}
            </div>
            <ul className="nav-list" aria-labelledby={`nav-${group.replace(/\s/g, "-")}`}>
              {items.map((item) => (
                <li key={item.to}>
                  <NavLink
                    to={item.to}
                    end={item.to === "/"}
                    onClick={onNavigate}
                    className={({ isActive }) => (isActive ? "nav-link is-active" : "nav-link")}
                  >
                    {item.label}
                    {group === "Local only" ? (
                      <span className="nav-lock" aria-hidden="true">
                        ⌁
                      </span>
                    ) : null}
                  </NavLink>
                </li>
              ))}
            </ul>
          </div>
        );
      })}
    </nav>
  );
}

export function Layout() {
  const { data } = useAsync("capabilities", () => api<{ mode: "local" | "public" }>("/capabilities"));
  const mode = data?.mode === "local" ? "local" : data?.mode === "public" ? "public" : null;
  const [drawerOpen, setDrawerOpen] = useState(false);
  const location = useLocation();
  const toggleRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    setDrawerOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    if (!drawerOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setDrawerOpen(false);
        toggleRef.current?.focus();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [drawerOpen]);

  return (
    <MotionProvider>
    <div className={`app-shell${drawerOpen ? " nav-open" : ""}`}>
      <IdenticonField variant="ambient" />
      <a className="skip-link" href="#main">
        Skip to content
      </a>
      <aside className="site-rail" aria-label="Sidebar">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true">
            ⌁
          </span>
          <div>
            <strong className="brand-name">github-radar</strong>
            <div className="brand-sub">signal field</div>
          </div>
        </div>
        <SidebarNav mode={mode} />
        <div className="rail-bottom">
          <p>
            Tracked dataset only — every signal links back to measured evidence. Missing ≠ zero.
          </p>
        </div>
      </aside>
      <div className="nav-overlay" hidden={!drawerOpen} onClick={() => setDrawerOpen(false)} />
      <header className="site-topbar">
        <button
          ref={toggleRef}
          type="button"
          className="menu-btn"
          aria-expanded={drawerOpen}
          aria-controls="mobile-drawer"
          aria-label={drawerOpen ? "Close navigation menu" : "Open navigation menu"}
          onClick={() => setDrawerOpen((v) => !v)}
        >
          ☰
        </button>
        <div className="crumb">
          <Link to="/">Explore</Link>
          <span aria-hidden="true">/</span>
          <strong>{location.pathname.split("/")[1] || "home"}</strong>
        </div>
        <SearchBox />
      </header>
      <div id="mobile-drawer" className="mobile-drawer" hidden={!drawerOpen}>
        <SidebarNav mode={mode} onNavigate={() => setDrawerOpen(false)} />
      </div>
      <main id="main" className="site-main">
        <DeploymentContext.Provider value={mode}>
          <Outlet />
        </DeploymentContext.Provider>
      </main>
      <footer className="site-footer">
        <p>
          github-radar · intelligence from the tracked dataset only — every signal
          links back to measured evidence.
        </p>
      </footer>
    </div>
    </MotionProvider>
  );
}
