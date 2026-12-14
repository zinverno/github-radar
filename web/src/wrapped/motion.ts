import { createContext, useContext, useLayoutEffect, useRef } from "react";

export const Motion = createContext(false);
export const ease = "cubic-bezier(.18,.75,.22,1)";

// Row positions are relative to the list. Recentring the chapter or scrolling isn't a rank change.
export function useRanks(rows: readonly unknown[], ru: boolean) {
  const ref = useRef<HTMLDivElement>(null);
  const enabled = useContext(Motion);
  const positions = useRef(new Map<string, number>());
  useLayoutEffect(() => {
    const list = ref.current;
    if (!list || !enabled || !list.animate) {
      positions.current.clear();
      return;
    }
    const before = positions.current;
    const items = [...list.querySelectorAll<HTMLElement>("[data-row]")];
    const after = new Map(items.map((item) => [item.dataset.row!, item.offsetTop]));
    positions.current = after;
    const jobs: Animation[] = [];
    items.forEach((item, i) => {
      const key = item.dataset.row!;
      const top = before.get(key);
      const delta = top === undefined ? 14 : top - after.get(key)!;
      if (!delta) return;
      jobs.push(
        item.animate(
          [
            { transform: `translateY(${delta}px)`, opacity: top === undefined ? 0 : 1 },
            { transform: "none", opacity: 1 },
          ],
          {
            duration: top === undefined ? 370 : 510,
            delay: top === undefined ? i * 42 : 0,
            easing: ease,
            fill: "backwards",
          },
        ),
      );
    });
    return () => {
      // A quick second selection starts at the in-flight location, not the abandoned destination.
      for (const job of jobs) {
        const node = (job.effect as KeyframeEffect).target as HTMLElement;
        if (node.isConnected && job.playState === "running") {
          const key = node.dataset.row!;
          const transform = getComputedStyle(node).transform;
          const y = transform === "none" ? 0 : new DOMMatrix(transform).m42;
          after.set(key, after.get(key)! + y);
        }
      }
      jobs.forEach((job) => job.cancel());
    };
  }, [enabled, rows, ru]);
  return ref;
}

// Decimal places match by significance, even if the separator or the number of digits changes.
export function reels(from: string, to: string, down: boolean, entry: boolean) {
  function slots(text: string) {
    const [whole, fraction = ""] = text.replace(/,(?=\d{3}\b)/g, "").split(/[.,]/);
    const digits = whole!.replace(/\D/g, "");
    return [digits, fraction.replace(/\D/g, "")] as const;
  }
  const [whole, fraction] = slots(from);
  let position = slots(to)[0].length;
  return Array.from(to, (char) => {
    if (!/\d/.test(char)) return char;
    const start = Number((position > 0 ? whole[whole.length - position] : fraction[-position]) ?? 0);
    position--;
    const direction = down ? -1 : 1;
    const steps = (Number(char) - start) * direction;
    const count = ((steps + 10) % 10) + (entry ? 10 : 0);
    const digits = Array.from({ length: count + 1 }, (_, i) => (start + direction * i + 20) % 10);
    return down ? digits.reverse() : digits;
  });
}
