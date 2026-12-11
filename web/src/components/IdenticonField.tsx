import { useEffect, useMemo, useState } from "react";

import { fieldTileInner } from "../lib/identicon";

type Props = {
  variant?: "hero" | "ambient";
};

/**
 * Decorative identicon field (own 5×5 symmetric seeds — not GitHub avatars).
 * Inline SVG only (CSP default-src 'self'); CSS transform drift; no per-frame DOM.
 */
export function IdenticonField({ variant = "ambient" }: Props) {
  const [userPaused, setUserPaused] = useState(false);
  const [systemReduced, setSystemReduced] = useState(false);
  const [hidden, setHidden] = useState(false);

  const inner1 = useMemo(() => fieldTileInner(1), []);
  const inner2 = useMemo(() => fieldTileInner(2), []);

  useEffect(() => {
    if (typeof window.matchMedia !== "function") return;
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    const apply = () => setSystemReduced(mq.matches);
    apply();
    mq.addEventListener("change", apply);
    return () => mq.removeEventListener("change", apply);
  }, []);

  useEffect(() => {
    const onVis = () => setHidden(document.hidden);
    document.addEventListener("visibilitychange", onVis);
    return () => document.removeEventListener("visibilitychange", onVis);
  }, []);

  const paused = userPaused || systemReduced || hidden;

  useEffect(() => {
    document.body.classList.toggle("motion-paused", paused);
  }, [paused]);

  return (
    <>
      <div
        className={`identicon-field identicon-field--${variant}${paused ? " is-paused" : ""}`}
        aria-hidden="true"
      >
        <svg className="identicon-field__svg" viewBox="0 0 560 480" preserveAspectRatio="xMidYMid slice">
          <g className="identicon-field__layer" dangerouslySetInnerHTML={{ __html: inner1 }} />
          <g className="identicon-field__layer identicon-field__layer--alt" dangerouslySetInnerHTML={{ __html: inner2 }} />
        </svg>
      </div>
      {variant === "hero" ? (
        <div className="identicon-field__motion">
          <button
            type="button"
            className="motion-toggle"
            aria-pressed={!userPaused}
            aria-label={
              systemReduced
                ? "Background animation disabled by reduced motion preference"
                : userPaused
                  ? "Resume background animation"
                  : "Pause background animation"
            }
            disabled={systemReduced}
            onClick={() => setUserPaused((v) => !v)}
          >
            {systemReduced ? "Reduced motion" : userPaused ? "Motion off" : "Motion on"}
          </button>
        </div>
      ) : null}
    </>
  );
}
