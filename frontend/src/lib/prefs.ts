// Small per-browser preferences. Nothing here is financial data.
import type { Scope } from "../api/types";

const KEYS = {
  scope: "bububook.lastScope",
  theme: "bububook.theme",
  onboarded: "bububook.onboarded",
} as const;

function read(key: string): string | null {
  try {
    return window.localStorage.getItem(key);
  } catch {
    return null;
  }
}

function write(key: string, value: string): void {
  try {
    window.localStorage.setItem(key, value);
  } catch {
    // Storage can be blocked; the preference then lasts for this page only.
  }
}

export function getLastScope(): Scope {
  const value = read(KEYS.scope);
  return value === "keluarga" || value === "bisnis" ? value : "pribadi";
}

export function setLastScope(scope: Scope): void {
  write(KEYS.scope, scope);
}

export type Theme = "light" | "dark";

export function getTheme(): Theme {
  return read(KEYS.theme) === "dark" ? "dark" : "light";
}

export function applyTheme(theme: Theme): void {
  document.documentElement.classList.toggle("dark", theme === "dark");
}

export function setTheme(theme: Theme): void {
  write(KEYS.theme, theme);
  applyTheme(theme);
  window.dispatchEvent(new Event(THEME_EVENT));
}

export function isOnboarded(): boolean {
  return read(KEYS.onboarded) === "1";
}

export function setOnboarded(): void {
  write(KEYS.onboarded, "1");
}

const THEME_EVENT = "bububook:theme";

/** Calls `listener` whenever the theme is changed from anywhere in the app. */
export function onThemeChange(listener: (theme: Theme) => void): () => void {
  const handler = () => listener(getTheme());
  window.addEventListener(THEME_EVENT, handler);
  return () => window.removeEventListener(THEME_EVENT, handler);
}
