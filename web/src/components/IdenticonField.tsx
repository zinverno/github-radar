import { useState } from "react";
import masks from "../brand/masks.json";
import { hash, identiconPathColor, identiconPathD } from "../lib/identicon";
import { useMotionState } from "./MotionContext";

type Mask = keyof typeof masks;

export function Mark({ name, size = 22 }: { name: Mask; size?: number }) {
  return (
    <svg className={`mark ${name}`} aria-hidden="true" viewBox="0 0 30 30" width={size} height={size}>
      <path fill="currentColor" d={masks[name].join("").split("").map((cell, i) =>
        cell === "1" ? `M${i % 5 * 6} ${Math.floor(i / 5) * 6}h5v5h-5z` : "").join("")} />
    </svg>
  );
}

export function Logo() {
  const { paused } = useMotionState();
  const [cycle, replay] = useState(0);
  return (
    <button className="brand-mark" disabled={paused} type="button" onClick={() => replay(cycle + 1)}
      title="Replay logo animation" aria-label="Replay logo animation">
      <svg key={cycle} aria-hidden="true" viewBox="0 0 29 29" width="29" height="29">
        {Array.from({ length: 25 }, (_, i) => {
          const bit = (name: Mask) => masks[name].join("")[i];
          return <rect key={i} x={i % 5 * 6} y={Math.floor(i / 5) * 6} width="5" height="5"
            fill="currentColor" opacity={bit("logo-signal")}
            className={`pixel scan-${bit("logo-scan")} link-${bit("logo-link")}`} />;
        })}
      </svg>
    </button>
  );
}

export function IdenticonField() {
  const { userPaused, systemReduced, paused, toggleUserPause } = useMotionState();
  return (
    <div className={`identicon-field${paused ? " is-paused" : ""}`}>
      <button type="button" className="motion" onClick={toggleUserPause} disabled={systemReduced}
        aria-pressed={!systemReduced && !userPaused} aria-label="Logo and background animation">
        <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true" fill="currentColor">
          <path d={paused ? "M4 2l10 6-10 6Z" : "M3 2h3v12H3zm7 0h3v12h-3z"} />
        </svg>
        {systemReduced ? "Reduced motion" : userPaused ? "Enable motion" : "Pause motion"}
      </button>
    </div>
  );
}

// A single, finite CSS animation in the Discover banner, independent of viewport area.
export function FieldArt() {
  return (
    <svg className="field-art" viewBox="0 0 520 312" aria-hidden="true" width="520" height="312">
      {Array.from({ length: 60 }, (_, i) => {
        const seed = `field:${i}`;
        return <path key={seed} d={identiconPathD(seed, i % 10 * 52, Math.floor(i / 10) * 52, 48)}
          opacity={0.45 + hash(seed) % 55 / 100} fill={identiconPathColor(seed)} />;
      })}
    </svg>
  );
}
