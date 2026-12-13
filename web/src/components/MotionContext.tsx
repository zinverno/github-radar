import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

type MotionState = {
  userPaused: boolean;
  systemReduced: boolean;
  tabHidden: boolean;
  paused: boolean;
  toggleUserPause: () => void;
};

const MotionContext = createContext<MotionState | null>(null);

/**
 * Single owner of IdenticonField motion preferences.
 * Hero and ambient instances share one pause flag; navigation remounts must
 * not leave a stale body.pause class or override the user's choice.
 */
export function MotionProvider({ children }: { children: ReactNode }) {
  const [userPaused, setUserPaused] = useState(false);
  const [systemReduced, setSystemReduced] = useState(false);
  const [tabHidden, setTabHidden] = useState(false);

  useEffect(() => {
    if (typeof window.matchMedia !== "function") return;
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    const apply = () => setSystemReduced(mq.matches);
    apply();
    mq.addEventListener("change", apply);
    return () => mq.removeEventListener("change", apply);
  }, []);

  useEffect(() => {
    const onVis = () => setTabHidden(document.hidden);
    onVis();
    document.addEventListener("visibilitychange", onVis);
    return () => document.removeEventListener("visibilitychange", onVis);
  }, []);

  const paused = userPaused || systemReduced || tabHidden;

  useEffect(() => {
    document.body.classList.toggle("motion-paused", paused);
    document.body.classList.toggle("motion-hidden", tabHidden && !userPaused && !systemReduced);
  }, [paused, tabHidden, userPaused, systemReduced]);

  // Clear global class if this provider unmounts (e.g. app shell teardown).
  useEffect(() => {
    return () => {
      document.body.classList.remove("motion-paused", "motion-hidden");
    };
  }, []);

  const toggleUserPause = useCallback(() => setUserPaused((v) => !v), []);

  const value = useMemo(
    () => ({ userPaused, systemReduced, tabHidden, paused, toggleUserPause }),
    [userPaused, systemReduced, tabHidden, paused, toggleUserPause],
  );

  return <MotionContext.Provider value={value}>{children}</MotionContext.Provider>;
}

// eslint-disable-next-line react-refresh/only-export-components
export function useMotionState(): MotionState {
  const ctx = useContext(MotionContext);
  if (!ctx) {
    throw new Error("useMotionState requires MotionProvider");
  }
  return ctx;
}
