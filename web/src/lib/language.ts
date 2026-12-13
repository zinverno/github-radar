import { explainRu } from "./explanations";
import { createContext, useContext, useLayoutEffect, useState } from "react";
import { formatters } from "./format";
import { messages, type Message } from "./messages";
import { observationWindowLabel, trendDisplay } from "./trends";
import type { Window } from "./types";

export type Language = "en" | "ru";
const key = "radar.language";

export function preferredLanguage(): Language {
  try {
    const saved = localStorage.getItem(key);
    if (saved === "ru" || saved === "en") return saved;
  } catch { /* Storage can be disabled. Switching still works in memory. */ }
  for (const locale of [...(navigator.languages ?? []), navigator.language]) {
    const code = locale?.toLowerCase().split("-")[0];
    if (code === "ru" || code === "en") return code;
  }
  return "en";
}

const forms = {
  projects: ["проект", "проекта", "проектов"],
  stars: ["звезда", "звезды", "звёзд"],
  forks: ["форк", "форка", "форков"],
  snapshots: ["снимок", "снимка", "снимков"],
  topics: ["тема", "темы", "тем"],
  days: ["день", "дня", "дней"],
  matches: ["совпадение", "совпадения", "совпадений"],
  nodes: ["узел", "узла", "узлов"],
  links: ["связь", "связи", "связей"],
  neighbors: ["сосед", "соседа", "соседей"],
  developers: ["разработчик", "разработчика", "разработчиков"],
  components: ["компонента", "компоненты", "компонент"],
  shared: ["общий проект", "общих проекта", "общих проектов"],
  related: ["связанная тема", "связанные темы", "связанных тем"],
};

function language(lang: Language) {
  const ru = lang === "ru";
  const plurals = new Intl.PluralRules(lang);
  const t = (id: Message): string => ru ? messages[id] : id;
  function word(n: number | null | undefined, unit: keyof typeof forms) {
    if (!ru) {
      const plural = unit === "shared" ? "shared projects" : unit === "related" ? "connected topics" : unit;
      return n === 1 ? plural.slice(0, -1) : plural;
    }
    const form = n == null ? "other" : plurals.select(n);
    return forms[unit][form === "one" ? 0 : form === "few" ? 1 : 2];
  }
  function label(value?: string | null) {
    if (!value) return "—";
    return ru && Object.hasOwn(messages, value) ? messages[value as Message] : value;
  }
  return {
    ...formatters(lang), lang, ru, t, word, label,
    explain: (text?: string | null) => ru && text ? explainRu(text) : text,
    trendDisplay: (trend: string) => label(trendDisplay(trend)),
    observationWindowLabel: (window: Window | null | undefined, days: number) =>
      observationWindowLabel(window, days, lang),
  };
}

const languages = { en: language("en"), ru: language("ru") };
export const LanguageContext = createContext(languages.en);
export function useI18n() {
  return useContext(LanguageContext);
}

export function useLanguagePreference() {
  const [lang, setLang] = useState(preferredLanguage);
  const strings = languages[lang];
  useLayoutEffect(() => {
    document.documentElement.lang = lang;
    document.title = "Radar · " + strings.t("Open source atlas");
  }, [lang, strings]);
  function choose(next: Language) {
    setLang(next);
    try { localStorage.setItem(key, next); } catch { /* In-memory only. */ }
  }
  return { strings, choose };
}
