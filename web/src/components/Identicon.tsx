import { identiconPathD } from "../lib/identicon";

/** Local identity tile. Never downloads profile images. */
export function Identicon({ seed, size = 32 }: { seed: string; size?: number }) {
  return (
    <svg
      className={`identicon-tile ${seed.startsWith("DEVELOPER:") ? "developers" : "projects"}`}
      viewBox="0 0 60 60" width={size} height={size} aria-hidden="true"
    >
      <path d={identiconPathD(seed, 0, 0, 60)} fill="currentColor" />
    </svg>
  );
}
