import { useContext, useLayoutEffect, useRef } from "react";
import { Motion, ease, reels } from "./motion";

type Props = { value: number | null; ru: boolean; suffix?: string; decimals?: number; signed?: boolean };

export function NumberRoll({ value, ru, suffix = "", decimals = 0, signed = false }: Props) {
  const enabled = useContext(Motion);
  const overlay = useRef<HTMLSpanElement>(null);
  const previous = useRef<{ value: number | null; text: string; ru: boolean }>();
  const text =
    value === null || !Number.isFinite(value)
      ? "—"
      : value.toLocaleString(ru ? "ru" : "en", {
          maximumFractionDigits: decimals,
          signDisplay: signed ? "exceptZero" : "auto",
        }) + suffix;

  useLayoutEffect(() => {
    const old = previous.current;
    previous.current = { value, text, ru };
    const node = overlay.current;
    if (
      !enabled ||
      !node?.animate ||
      text === "—" ||
      value === null ||
      (!old && value === 0) ||
      (old && (old.ru !== ru || old.text === text))
    )
      return;
    const entry = old?.value == null;
    const down = !entry && old.value! > value;
    const animations: Animation[] = [];
    // Preserve the full starting value when a leading digit or decimal place disappears.
    if (!entry && old.text.replace(/\d/g, "#") !== text.replace(/\d/g, "#")) {
      node.dataset.previous = old.text;
    }
    for (const lane of reels(old?.text ?? "0", text, down, entry)) {
      if (typeof lane === "string" || lane.length === 1) {
        node.append(String(lane));
        continue;
      }
      const box = document.createElement("span");
      const strip = document.createElement("span");
      strip.textContent = lane.join("\n");
      box.append(strip);
      node.append(box);
      const end = `translateY(-${((lane.length - 1) * 100) / lane.length}%)`;
      animations.push(
        strip.animate([{ transform: down ? end : "none" }, { transform: down ? "none" : end }], {
          duration: entry ? 970 : 495,
          delay: animations.length * 21,
          easing: ease,
          fill: "both",
        }),
      );
    }
    const clear = () => {
      delete node.dataset.previous;
      node.replaceChildren();
      animations.forEach((a) => a.cancel());
    };
    const last = animations.at(-1);
    if (!last) return clear();
    last.onfinish = clear;
    return () => {
      last.onfinish = null;
      clear();
    };
  }, [enabled, ru, text, value]);

  return (
    <div className="w26-big w26-number" role="img" aria-label={text}>
      <span aria-hidden="true">{text}</span>
      <span aria-hidden="true" className="w26-reels" ref={overlay} />
    </div>
  );
}
