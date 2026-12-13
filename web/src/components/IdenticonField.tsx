import { useI18n } from "../lib/language";
import { useId, useState } from "react";
import masks from "../brand/masks.json";
import { identicon, maskPath } from "../lib/identicon";
import { useMotionState } from "./MotionContext";

type Mask = keyof typeof masks;

export function Mark({ name, size = 22 }: { name: Mask; size?: number }) {
  return (
    <svg className={`mark ${name}`} aria-hidden="true" viewBox="0 0 5 5" width={size} height={size}
      shapeRendering="crispEdges">
      <path fill="currentColor" d={maskPath(masks[name])} />
    </svg>
  );
}

export function Logo() {
  const { t } = useI18n();
  const { paused } = useMotionState();
  const [cycle, replay] = useState(0);
  return (
    <button className="brand-mark" disabled={paused} type="button" onClick={() => replay(cycle + 1)}
      title={t("Replay logo animation")} aria-label={t("Replay logo animation")}>
      <svg key={cycle} aria-hidden="true" viewBox="0 0 5 5" width="30" height="30" shapeRendering="crispEdges">
        {Array.from({ length: 25 }, (_, i) => {
          const bit = (name: Mask) => masks[name].join("")[i];
          return <rect key={i} x={i % 5} y={Math.floor(i / 5)} width="1" height="1"
            fill="currentColor" opacity={bit("logo-signal")}
            className={`pixel scan-${bit("logo-scan")} link-${bit("logo-link")}`} />;
        })}
      </svg>
    </button>
  );
}

export function IdenticonField() {
  const { t } = useI18n();
  const { userPaused, systemReduced, paused, toggleUserPause } = useMotionState();
  return (
    <div className={`identicon-field${paused ? " is-paused" : ""}`}>
      <button type="button" className="motion" onClick={toggleUserPause} disabled={systemReduced}
        aria-pressed={!systemReduced && !userPaused} aria-label={t("Logo and background animation")}>
        {!systemReduced && <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true" fill="currentColor">
          <path d={paused ? "M4 2l10 6-10 6Z" : "M3 2h3v12H3zm7 0h3v12h-3z"} />
        </svg>}
        {systemReduced ? t("Reduced motion") : userPaused ? t("Enable motion") : t("Pause motion")}
      </button>
    </div>
  );
}

// Keep the dim columns beside the text while the marks travel through them.
const columnFade = Array.from({ length: 10 }, (_, i) => (
  <rect key={i} x={i * 52} width="52" height="312" fill="white" opacity={(i + 1) / 10} />
));

const field = Array.from({ length: 60 }, (_, i) => {
  const { path, color } = identicon(`field:${i}`);
  const transform = `translate(${i % 10 * 52} ${Math.floor(i / 10) * 52}) scale(7)`;
  const opacity = 0.45 + (i * 17 % 53) / 100;
  if (i % 3 !== 2) return <path key={i} d={path} transform={transform} opacity={opacity} fill={color} />;

  // The overlay includes the base so adjoining cells share one fill even at fractional DPR.
  const expanded = path + identicon(`field:${i}:alt`).path;
  return (
    <g key={i} transform={transform} opacity={opacity} fill={color}>
      <path d={path} />
      <path className="field-swap" style={{ animationDelay: `${i * 1700 % 12000}ms` }} d={expanded} opacity="0" />
    </g>
  );
});

export function FieldArt() {
  const tile = useId();
  const fade = `${tile}-fade`;
  return (
    <div className="field-art" aria-hidden="true" style={{ maskImage: `url(#${fade})` }}>
      <svg width="1040" height="312" viewBox="0 0 1040 312" shapeRendering="crispEdges">
        <mask id={fade} maskUnits="userSpaceOnUse" x="0" y="0" width="520" height="312">
          {columnFade}
        </mask>
        <g id={tile}>{field}</g>
        <use href={`#${tile}`} x="520" />
      </svg>
    </div>
  );
}
