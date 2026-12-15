import { lazy, Suspense, useCallback, useEffect, useMemo, useLayoutEffect, useRef, useState, type CSSProperties } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { Mark } from "../components/IdenticonField";
import { useLanguagePreference } from "../lib/language";
import { Chapters } from "./Chapters";
import type { Selection } from "./IndexList";
import type { Reading } from "./personal/snapshots";
import { Motion } from "./motion";
import { Mosaic } from "./Mosaic";
import { personalEntry, profilePath, root, wrappedRoute } from "./paths";
import "./wrapped.css";

const IndexList = lazy(() => import("./IndexList"));
const motion = "(prefers-reduced-motion: no-preference)";
const Personal = lazy(() => import("./personal/Personal"));

export default function Wrapped() {
  const location = useLocation();
  const route = useMemo(() => wrappedRoute(location), [location]);
  const canonical = route.path(route.active);
  if (location.pathname !== canonical || location.search || location.hash) {
    return <Navigate to={canonical} replace />;
  }
  return <Story route={route} />;
}

function Story({ route }: { route: ReturnType<typeof wrappedRoute> }) {
  const { strings: { ru, lang }, choose } = useLanguagePreference();
  const navigate = useNavigate();
  const { personal, report, profile, sample, active, chapters, path } = route;
  const media = useMemo(() => window.matchMedia?.(motion), []);
  const [paused, setPaused] = useState(false);
  const [available, setAvailable] = useState(() => !!media?.matches && !document.hidden);
  useLayoutEffect(() => {
    const sync = () => setAvailable(!!media?.matches && !document.hidden);
    media?.addEventListener("change", sync);
    document.addEventListener("visibilitychange", sync);
    return () => {
      media?.removeEventListener("change", sync);
      document.removeEventListener("visibilitychange", sync);
    };
  }, [media]);
  const enabled = available && !paused && !report;
  const motionLabel = paused ? (ru ? "Включить анимацию" : "Enable motion") : (ru ? "Отключить анимацию" : "Disable motion");
  const [reading, setReading] = useState<Reading>();
  // A URL never initiates a profile lookup. Restore the requested chapter after explicit submission.
  const intro = personal && !sample && (!profile || reading?.login.toLowerCase() !== profile.toLowerCase());
  const [filtered, setFiltered] = useState(false);
  const [visible, setVisible] = useState(active);
  const index = report ? visible : active;
  const [panel, setPanel] = useState<Selection | "contents" | null>(null);
  const [turn, setTurn] = useState<{ from: number; to: number } | null>(null);
  const dialog = useRef<HTMLDialogElement>(null);
  const title = intro ? "Personal Wrapped" : chapters[index]![ru ? 1 : 2];
  const go = useCallback((i: number, asReport = report) => {
    if (turn) return;
    dialog.current?.close();
    if (!report && !asReport && i !== active && enabled) {
      setTurn({ from: active, to: i });
      return;
    }
    if (i === active && asReport === report) {
      document.getElementById(chapters[i]![0])?.scrollIntoView();
      return;
    }
    navigate(path(i, asReport));
  }, [active, chapters, enabled, navigate, path, report, turn]);

  const revealing = turn?.to === active;
  const advance = useCallback(() => {
    if (turn && !revealing) navigate(path(turn.to));
    else setTurn(null);
  }, [navigate, path, revealing, turn]);

  useLayoutEffect(() => {
    if (!turn) return;
    if (!enabled) { advance(); setTurn(null); return; }
    const cancel = () => setTurn(null);
    // A lost animationend must not skip the covered frame and expose the swap.
    const timeout = window.setTimeout(advance, 1200);
    window.addEventListener("popstate", cancel);
    return () => {
      clearTimeout(timeout);
      window.removeEventListener("popstate", cancel);
    };
  }, [advance, turn, enabled]);

  useLayoutEffect(() => {
    if (intro) { document.querySelector(".w26")?.scrollIntoView(); return; }
    const section = document.getElementById(chapters[active]![0]);
    section?.scrollIntoView({ block: "start" });
    section?.focus({ preventScroll: true });
    if (!report) return;
    function current() {
      const row = chapters.findIndex(([id]) => document.getElementById(id)!.getBoundingClientRect().bottom > innerHeight / 2);
      if (row >= 0) setVisible(row);
    }
    current();
    window.addEventListener("scroll", current, { passive: true });
    return () => window.removeEventListener("scroll", current);
  }, [active, chapters, intro, report]);

  useEffect(() => {
    document.title = title + " · Radar Wrapped 2026";
  }, [title, lang]);

  useEffect(() => {
    if (panel) dialog.current?.showModal();
  }, [panel]);

  useLayoutEffect(() => {
    if (panel || report || intro) return;
    function key(e: KeyboardEvent) {
      if (e.altKey || e.ctrlKey || e.metaKey || e.shiftKey || e.defaultPrevented ||
          (e.target instanceof Element && e.target.closest("input:not([type=checkbox]),select,textarea,dialog,[contenteditable]"))) return;
      const next = new Map([["ArrowLeft", active - 1], ["ArrowRight", active + 1], ["Home", 0], ["End", chapters.length - 1]]).get(e.key);
      if (next === undefined || !chapters[next]) return;
      e.preventDefault();
      go(next);
    }
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [active, chapters, go, intro, panel, report]);

  const accent = (i: number) => ({ "--accent": chapters[i]![3] }) as CSSProperties;
  const number = (i: number) => String(i + 1).padStart(2, "0");
  const contents = ru ? "Все главы" : "Chapters";
  const next = index === chapters.length - 1 ? (ru ? "К началу" : "Restart") : (ru ? "Дальше" : "Next");

  return <div className={"w26" + (report ? " w26-report" : "") + (enabled ? "" : " w26-still")} style={accent(index)}>
    <header className="w26-head">
      <Link to="/" className="w26-brand"><Mark name="logo-signal" size={25} />GitHub Radar</Link>
      {personal ? <Link onClick={() => setTurn(null)} className="w26-mode" to={intro ? root : personalEntry}>
        {intro ? (ru ? "Общие итоги" : "Overview") : (ru ? "Профили" : "Profiles")}
      </Link> : <button className="w26-mode" onClick={() => go(index, !report)}>
        <svg width="18" height="18" viewBox="0 0 18 18" fill="none" stroke="currentColor" strokeWidth="1.7" aria-hidden="true">
          <path d={report ? "M4 3L15 9L4 15Z" : "M2 4H16M2 9H16M2 14H12"}/>
        </svg>
        {report ? (ru ? "История" : "Story") : (ru ? "Отчёт" : "Report")}
      </button>}
      {!personal && report && <Link className="w26-mode" to="/statistics/2026">R11</Link>}
      {!report && available && <button className="w26-motion" aria-label={motionLabel} title={motionLabel} onClick={() => setPaused(!paused)}>
        <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true" fill="currentColor">
          <path d={paused ? "M4 2L14 8L4 14Z" : "M3 2h3v12H3zM10 2h3v12h-3z"}/>
        </svg>
      </button>}
      <div className="w26-langs" role="group" aria-label={ru ? "Язык" : "Language"}>
        {(["ru", "en"] as const).map(l => <button key={l} lang={l} aria-label={l === "ru" ? "Русский" : "English"}
          aria-pressed={lang === l} onClick={() => choose(l)}>{l.toUpperCase()}</button>)}
      </div>
    </header>
    <div role="main" className="w26-main" aria-label="Radar Wrapped 2026">
      <Motion.Provider value={enabled}>
      {intro ? <Personal key={profile} ru={ru} profile={profile} onLaunch={(source, id, result) => {
        setReading(result);
        const resume = source === "profile" && profile?.toLowerCase() === id.toLowerCase();
        if (!resume) navigate(profilePath(source, id));
      }}/> : chapters.map(([id, name, en], i) => (report || i === active) && <section id={id} key={id} tabIndex={-1}
        aria-label={ru ? name : en} className={"w26-slide w26-" + id} style={accent(i)}>
        {personal ? <Personal ru={ru} sample={sample} profile={profile} reading={reading} index={i}/> :
          <Chapters index={i} ru={ru} go={go} filtered={filtered} report={report}
            toggle={<label className="w26-filter">
              <input type="checkbox" checked={filtered} onChange={e=>setFiltered(e.target.checked)}/>
              {ru ? "Исключить явные метки ИИ" : "Exclude explicit AI tags"}
            </label>}
            inspect={selection=>setPanel({...selection, filtered: i !== 9 && filtered})} />}
      </section>)}
      </Motion.Provider>
    </div>
    {!intro && <footer className="w26-foot">
      <button className="w26-contents" onClick={() => setPanel("contents")} aria-label={contents} title={contents}>
        <Mark name="projects" size={17} /><span aria-live="polite">{number(index)} <i>/ {chapters.length}</i></span>
        <span className="w26-current">{title}</span>
      </button>
      <nav aria-label={contents}>{chapters.map(([id, name, en], i) =>
        <button key={id} className={i < index ? "past" : ""} title={ru ? name : en} aria-label={ru ? name : en}
          aria-current={index === i ? "step" : undefined} onClick={() => go(i)} />)}</nav>
      <button className="w26-round" disabled={!index} aria-label={ru ? "Назад" : "Previous"} onClick={() => go(index - 1)}>←</button>
      <button className="w26-round next" aria-label={next} title={next} onClick={() => go((index + 1) % chapters.length)}>{index === chapters.length - 1 ? "↺" : "→"}</button>
    </footer>}
    <dialog ref={dialog} onClose={() => setPanel(null)} aria-label={panel === "contents" ? contents : (ru ? "Участники рейтинга" : "Ranked projects")}>
      <button className="w26-close" onClick={() => dialog.current?.close()} aria-label={ru ? "Закрыть" : "Close"}>×</button>
      {panel === "contents" ? <div className="w26-toc">
        <h2>{contents}</h2>
        {chapters.map(([id, name, en], i) => <button style={accent(i)} key={id} onClick={() => go(i)}>
          <b>{number(i)}</b>{ru ? name : en}</button>)}
      </div> : panel && <Suspense fallback={<p>{ru ? "Загрузка…" : "Loading…"}</p>}>
        <IndexList selection={panel} ru={ru} />
      </Suspense>}
    </dialog>
    {turn && <Mosaic {...turn} revealing={revealing} onPhaseEnd={advance} />}
  </div>;
}
