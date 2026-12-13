import { useI18n } from "../lib/language";
import { search } from "../lib/endpoints";
import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import type { SearchResult } from "../lib/types";
import { Identicon } from "./Identicon";

export function CatalogSearch() {
  const { t } = useI18n();
  const [q, setQ] = useState("");
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const [retry, setRetry] = useState(0);
  const [result, setResult] = useState<SearchResult | "error" | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const box = useRef<HTMLDivElement>(null);
  const navigate = useNavigate();
  const term = q.trim();

  useEffect(() => {
    const shortcut = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        input.current?.focus();
        input.current?.select();
        setOpen(true);
      }
    };
    const close = (e: PointerEvent) => {
      if (!box.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("keydown", shortcut);
    document.addEventListener("pointerdown", close);
    return () => {
      document.removeEventListener("keydown", shortcut);
      document.removeEventListener("pointerdown", close);
    };
  }, []);

  useEffect(() => {
    if (!term || !open) return;
    const controller = new AbortController();
    const timer = window.setTimeout(async () => {
      try {
        const body = await search(term, 8, controller.signal);
        if (!controller.signal.aborted) setResult(body);
      } catch {
        if (!controller.signal.aborted) setResult("error");
      }
    }, 250);
    return () => { clearTimeout(timer); controller.abort(); };
  }, [term, open, retry]);

  const data = result === "error" ? null : result;
  const items = [
    ...(data?.repositories ?? []).map(r => ({ group: t("Projects"), name: r.full_name, path: `/repositories/${r.full_name}`, kind: "REPOSITORY" as const, id: r.id ?? r.full_name })),
    ...(data?.topics ?? []).map(topic => ({ group: t("Topics"), name: topic.name, path: `/topics/${encodeURIComponent(topic.name)}`, kind: "TOPIC" as const, id: topic.name })),
    ...(data?.developers ?? []).map(d => ({ group: t("Developers"), name: d.login, path: `/developers/${encodeURIComponent(d.login)}`, kind: "DEVELOPER" as const, id: d.login })),
  ];
  const expanded = open && !!term;
  useEffect(() => {
    if (expanded) document.getElementById(`match-${active}`)?.scrollIntoView?.({ block: "nearest" });
  }, [expanded, active]);
  function change(text: string) {
    if (text.trim() !== term) setResult(null);
    setQ(text);
    setActive(0);
    setOpen(!!text.trim());
  }
  function visit(index: number) {
    const item = items[index];
    if (!item || !expanded) return;
    change("");
    input.current?.blur();
    navigate(item.path);
  }
  return (
    <div className="topsearch" ref={box} onBlur={e => {
      if (!e.currentTarget.contains(e.relatedTarget)) setOpen(false);
    }} onKeyDown={e => { if (e.key === "Escape") { input.current?.focus(); change(""); } }}>
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
        <circle cx="10" cy="10" r="7" /><path d="m15 15 6 6" />
      </svg>
      <input ref={input} id="global-search" role="combobox" autoComplete="off"
        aria-label={t("Search tracked repositories, topics and developers")} placeholder={t("Search the entire catalog…")}
        aria-expanded={expanded} aria-controls="global-search-results" aria-autocomplete="list"
        aria-activedescendant={expanded && items[active] ? `match-${active}` : undefined}
        value={q} onFocus={() => setOpen(true)} onChange={e => change(e.target.value)}
        onKeyDown={e => {
          if (e.key === "Enter") { e.preventDefault(); visit(active); }
          if (items.length && ["ArrowUp", "ArrowDown"].includes(e.key)) {
            e.preventDefault();
            setOpen(true);
            setActive((active + (e.key === "ArrowDown" ? 1 : -1) + items.length) % items.length);
          }
        }} />
      {q ? <button type="button" aria-label={t("Clear search")} onClick={() => { input.current?.focus(); change(""); }}>×</button> : <kbd>⌘ / Ctrl K</kbd>}
      <div className="search-popup" hidden={!expanded}>
        <div className="search-note" role="status">{t("Tracked catalog ·")} {result === "error" ? t("Search unavailable") :
          !result ? t("Searching…") : items.length ? t("Up to 8 per group") : t("No matching results")}</div>
        {result === "error" && <button className="button" onClick={() => {
          input.current?.focus(); setResult(null); setRetry(retry + 1);
        }}>{t("Retry")}</button>}
        <div id="global-search-results" role="listbox" aria-label={t("Matching entities")} hidden={!expanded}>
          {items.map((item, i) => (
            <div key={item.path} role="presentation">
              {items[i - 1]?.group !== item.group && <div className="eyebrow">{item.group}</div>}
              <button id={`match-${i}`} type="button" tabIndex={-1} role="option"
                aria-selected={i === active} aria-label={`${item.group}, ${item.name}`}
                onMouseDown={e => e.preventDefault()} onClick={() => visit(i)}>
                <Identicon kind={item.kind} id={item.id} size={28} />{item.name}
              </button>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
