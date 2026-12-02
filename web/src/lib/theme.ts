import { useSyncExternalStore } from "react";

export type ThemeMode = "light" | "dark";

// Keep one saved theme preference shared by the dashboard and every course page.
const listeners = new Set<() => void>();
let currentTheme: ThemeMode = "light";

function readTheme(): ThemeMode {
  try {
    currentTheme = localStorage.getItem("attendance-theme") === "dark" ? "dark" : "light";
  } catch {
    // Storage is unavailable; keep the choice made on this page.
  }
  return currentTheme;
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  window.addEventListener("storage", listener);
  return () => {
    listeners.delete(listener);
    window.removeEventListener("storage", listener);
  };
}

export function useTheme(): ThemeMode {
  return useSyncExternalStore<ThemeMode>(
    subscribe,
    readTheme,
    () => "light",
  );
}

export function saveThemePreference(theme: ThemeMode) {
  currentTheme = theme;
  try {
    localStorage.setItem("attendance-theme", theme);
  } catch {
    // Keep the selection for this page even when browser storage is unavailable.
  }
  listeners.forEach((listener) => listener());
}
