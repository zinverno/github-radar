import { useMemo, useState } from "react";
import { span, valid, type WindowStats } from "./metrics";

const movements: Record<string, number> = {
  ArrowLeft: -7,
  ArrowRight: 7,
  ArrowUp: -1,
  ArrowDown: 1,
  Home: -span,
  End: span,
};

export function Calendar({ days, offset, ru }: { days: WindowStats["days"]; offset: number; ru: boolean }) {
  const [selected, select] = useState(() =>
    days.indexOf(Math.max(...days.slice(offset).filter(valid)), offset),
  );
  const day = selected < 0 ? offset : selected;
  const cells = useMemo(
    () =>
      days.map((n, i) => (
        <i
          key={i}
          style={{ gridColumn: Math.floor((i + 3) / 7) + 1, gridRow: ((i + 3) % 7) + 1 }}
          data-level={i < offset || !valid(n) ? "missing" : n <= 1 ? n : n <= 3 ? 2 : 3}
          onPointerEnter={() => select(i)}
          onClick={() => select(i)}
        />
      )),
    [days, offset],
  );
  const date = new Intl.DateTimeFormat(ru ? "ru" : "en", {
    timeZone: "UTC",
    day: "numeric",
    month: "short",
    year: "numeric",
  }).format(Date.UTC(2026, 0, day + 1));
  const label =
    day < offset
      ? ru
        ? "До регистрации"
        : "Before joining"
      : valid(days[day])
        ? days[day].toLocaleString(ru ? "ru" : "en")
        : ru
          ? "Нет данных"
          : "Unavailable";
  const move = (step: number) => select(Math.min(span - 1, Math.max(0, day + step)));
  return (
    <>
      <div className="wp-day">
        <button aria-label={ru ? "Предыдущий день" : "Previous day"} disabled={!day} onClick={() => move(-1)}>
          ←
        </button>
        <output>
          {date} · <strong>{label}</strong>
        </output>
        <button
          aria-label={ru ? "Следующий день" : "Next day"}
          disabled={day === span - 1}
          onClick={() => move(1)}
        >
          →
        </button>
      </div>
      <div
        className="wp-calendar"
        role="slider"
        aria-label={ru ? "События по дням, UTC" : "Daily contributions, UTC"}
        aria-valuemin={1}
        aria-valuemax={span}
        aria-valuenow={day + 1}
        aria-valuetext={date + " · " + label}
        tabIndex={0}
        onKeyDown={(e) => {
          if (!Object.hasOwn(movements, e.key) || e.altKey || e.ctrlKey || e.metaKey) return;
          e.preventDefault();
          move(movements[e.key]!);
        }}
      >
        {cells}
        <b
          aria-hidden="true"
          style={{ gridColumn: Math.floor((day + 3) / 7) + 1, gridRow: ((day + 3) % 7) + 1 }}
        />
      </div>
      <small>
        {ru ? "Янв – дек · Пн сверху · событий в день" : "Jan – Dec · Mon first · contributions per day"}
      </small>
      <div className="wp-key">
        {["0", "1", "2–3", "4+"].map((x, i) => (
          <span key={x}>
            <i data-level={i} />
            {x}
          </span>
        ))}
        {(!!offset || days.some((n) => !valid(n))) && (
          <small>{ru ? "Пусто — нет данных" : "Blank · unavailable"}</small>
        )}
      </div>
    </>
  );
}
