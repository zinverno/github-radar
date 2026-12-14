import { lazy, Suspense, useCallback, useEffect, useLayoutEffect, useRef, useState, type CSSProperties } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { Mark } from "../components/IdenticonField";
import { useLanguagePreference } from "../lib/language";
import { Chapters } from "./Chapters";
import type { Selection } from "./IndexList";
import type { Reading } from "./personal/snapshots";
import { Mosaic } from "./Mosaic";
import "./wrapped.css";

const IndexList = lazy(() => import("./IndexList"));
const motion = "(prefers-reduced-motion: no-preference)";
const Personal = lazy(() => import("./personal/Personal"));
const personalChapters = [
  ["year", "Твой год в цифрах", "Your year in numbers", "#c3fb62"],
  ["compare", "Ты против себя", "You vs. you", "#ffb252"],
  ["ecosystem", "Ты и экосистема", "Your ecosystem", "#69e9d8"],
  ["archetype", "Твой архетип", "Your archetype", "#c5a5ff"],
] as const;
const general = [
  ["start", "Обзор", "Overview", "#c3fb62"],
  ["leaders", "Проекты года", "Projects of the year", "#ffb252"],
  ["depth", "Глубина рейтинга", "Ranking depth", "#c5a5ff"],
  ["languages", "Языки и лицензии", "Languages & licenses", "#69e9d8"],
  ["pairs", "Пересечения", "Intersections", "#ff90c5"],
  ["calendar", "Календарь", "Calendar", "#ffad78"],
  ["attention", "Внимание", "Attention", "#9ebaff"],
  ["finds", "За рамками топа", "Off the charts", "#c3fb62"],
  ["share", "Итоги на память", "Take it with you", "#ff99cb"],
  ["sources", "Методика", "Method", "#b8abff"],
] as const;

export default function Wrapped() {
  const { strings: { ru, lang }, choose } = useLanguagePreference();
  const { hash, search } = useLocation();
  const navigate = useNavigate();
  const params = new URLSearchParams(search);
  const personal = params.get("mode") === "personal";
  const sample = params.get("sample");
  const [reading, setReading] = useState<Reading>();
  const profile = params.get("profile");
  const intro = personal && sample === null && profile === null;
  const report = params.get("mode") === "report";
  const chapters = personal ? personalChapters : general;
  const [filtered, setFiltered] = useState(false);
  const active = Math.max(0, chapters.findIndex(([id]) => hash === "#" + id));
  const [visible, setVisible] = useState(active);
  const index = report ? visible : active;
  const [panel, setPanel] = useState<Selection | "contents" | null>(null);
  const [turn, setTurn] = useState<{ from: number; to: number } | null>(null);
  const dialog = useRef<HTMLDialogElement>(null);
  const title = chapters[index]![ru ? 1 : 2];
  const go = useCallback((i: number, asReport = report) => {
    if (turn) return;
    dialog.current?.close();
    if (!report && !asReport && i !== active && window.matchMedia?.(motion).matches) {
      setTurn({ from: active, to: i });
      return;
    }
    const id = chapters[i]![0];
    if (hash === "#" + id && asReport === report) document.getElementById(id)?.scrollIntoView();
    navigate({ search: personal ? search : asReport ? "?mode=report" : "", hash: "#" + id });
  }, [active, chapters, hash, navigate, personal, report, search, turn]);

  const revealing = turn?.to === active;
  const advance = useCallback(() => {
    if (turn && !revealing) navigate({ search: personal ? search : "", hash: "#" + chapters[turn.to]![0] });
    else setTurn(null);
  }, [chapters, navigate, personal, revealing, search, turn]);

  useLayoutEffect(() => {
    if (!turn) return;
    const media = window.matchMedia(motion);
    const cancel = () => setTurn(null);
    const finish = () => { advance(); cancel(); };
    // A lost animationend must not skip the covered frame and expose the swap.
    const timeout = window.setTimeout(advance, 1200);
    media.addEventListener("change", finish);
    window.addEventListener("popstate", cancel);
    return () => {
      clearTimeout(timeout);
      media.removeEventListener("change", finish);
      window.removeEventListener("popstate", cancel);
    };
  }, [advance, turn]);

  useLayoutEffect(() => {
    if (intro) { window.scrollTo?.(0, 0); return; }
    const section = document.getElementById(chapters[active]![0]);
    section?.scrollIntoView({ block: "start" });
    if (hash) section?.focus({ preventScroll: true });
    if (!report) return;
    function current() {
      const row = chapters.findIndex(([id]) => document.getElementById(id)!.getBoundingClientRect().bottom > innerHeight / 2);
      if (row >= 0) setVisible(row);
    }
    current();
    window.addEventListener("scroll", current, { passive: true });
    return () => window.removeEventListener("scroll", current);
  }, [active, chapters, hash, intro, report]);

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

  return <div className={"w26" + (report ? " w26-report" : "")} style={accent(index)}>
    <header className="w26-head">
      <Link to="/" className="w26-brand"><Mark name="logo-signal" size={25} />GitHub Radar</Link>
      {personal ? <Link onClick={() => setTurn(null)} className="w26-mode" to={intro ? "/2026#sources" : "?mode=personal"}>
        {intro ? (ru ? "Общие итоги" : "Overview") : (ru ? "Профили" : "Profiles")}
      </Link> : <button className="w26-mode" onClick={() => go(index, !report)}>
        <svg width="18" height="18" viewBox="0 0 18 18" fill="none" stroke="currentColor" strokeWidth="1.7" aria-hidden="true">
          <path d={report ? "M4 3L15 9L4 15Z" : "M2 4H16M2 9H16M2 14H12"}/>
        </svg>
        {report ? (ru ? "История" : "Story") : (ru ? "Отчёт" : "Report")}
      </button>}
      <div className="w26-langs" role="group" aria-label={ru ? "Язык" : "Language"}>
        {(["ru", "en"] as const).map(l => <button key={l} lang={l} aria-label={l === "ru" ? "Русский" : "English"}
          aria-pressed={lang === l} onClick={() => choose(l)}>{l.toUpperCase()}</button>)}
      </div>
    </header>
    <div role="main" className="w26-main" aria-label="Radar Wrapped 2026">
      {intro ? <Personal ru={ru} onLaunch={(source, id, result) => {
        setReading(result);
        navigate("?mode=personal&" + source + "=" + encodeURIComponent(id) + "#year");
      }}/> : chapters.map(([id, name, en], i) => (report || i === active) && <section id={id} key={id} tabIndex={-1}
        aria-label={ru ? name : en} className={"w26-slide w26-" + id} style={accent(i)}>
        {personal ? <Personal ru={ru} sample={sample} profile={profile} reading={reading} index={i}/> :
          <Chapters index={i} ru={ru} go={go} filtered={filtered}
            toggle={<label className="w26-filter">
              <input type="checkbox" checked={filtered} onChange={e=>setFiltered(e.target.checked)}/>
              {ru ? "Исключить явные метки ИИ" : "Exclude explicit AI tags"}
            </label>}
            inspect={selection=>setPanel({...selection, filtered: i !== 9 && filtered})} />}
      </section>)}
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
