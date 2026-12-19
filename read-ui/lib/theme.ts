/** The reader's choice; "system" follows the device and is what nobody has chosen yet. */
export type ThemeChoice = "light" | "dark" | "system";
export type Theme = "light" | "dark";

const KEY = "wdb-theme";
const DARK_QUERY = "(prefers-color-scheme: dark)";

/**
 * Inline in <head> (app/layout.tsx): sets the theme before the first paint, so a dark reader never
 * sees a white flash. Mirrors `applyChoice`.
 */
export const THEME_SCRIPT = `(function(){try{var c=localStorage.getItem("${KEY}");var d=c==="dark"||(c!=="light"&&matchMedia("${DARK_QUERY}").matches);document.documentElement.dataset.theme=d?"dark":"light"}catch(e){}})()`;

export function readChoice(): ThemeChoice {
  try {
    const c = localStorage.getItem(KEY);
    return c === "light" || c === "dark" ? c : "system";
  } catch {
    return "system";
  }
}

/** Saves the choice for this browser and puts the theme it means on screen. */
export function applyChoice(choice: ThemeChoice): void {
  try {
    if (choice === "system") localStorage.removeItem(KEY);
    else localStorage.setItem(KEY, choice);
  } catch {
    /* storage blocked: the theme still changes for this visit */
  }
  const dark = choice === "dark" || (choice === "system" && matchMedia(DARK_QUERY).matches);
  document.documentElement.dataset.theme = dark ? "dark" : "light";
}

/** Keeps "system" in step with the device, and every open tab in step with the last choice. */
export function followTheme(): () => void {
  const media = matchMedia(DARK_QUERY);
  const sync = () => applyChoice(readChoice());
  const onStorage = (e: StorageEvent) => e.key === KEY && sync();
  media.addEventListener("change", sync);
  window.addEventListener("storage", onStorage);
  return () => {
    media.removeEventListener("change", sync);
    window.removeEventListener("storage", onStorage);
  };
}
