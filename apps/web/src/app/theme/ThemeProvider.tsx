import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

export type ThemeSetting = "light" | "dark" | "system";
type ThemeContextValue = { theme: ThemeSetting; setTheme: (theme: ThemeSetting) => void };
const ThemeContext = createContext<ThemeContextValue | null>(null);
const THEME_KEY = "pharma-intelligence-theme";

function storedTheme(): ThemeSetting {
  try {
    const value = window.localStorage.getItem(THEME_KEY);
    return value === "dark" || value === "light" || value === "system" ? value : "system";
  } catch {
    return "system";
  }
}

function resolvedTheme(theme: ThemeSetting): "light" | "dark" {
  return theme === "system" ? (window.matchMedia?.("(prefers-color-scheme: dark)")?.matches ? "dark" : "light") : theme;
}

function applyTheme(theme: ThemeSetting) {
  const resolved = resolvedTheme(theme);
  document.documentElement.dataset.theme = resolved;
  document.documentElement.style.colorScheme = resolved;
}

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setThemeState] = useState<ThemeSetting>(storedTheme);
  const setTheme = useCallback((next: ThemeSetting) => {
    setThemeState(next);
    try { window.localStorage.setItem(THEME_KEY, next); } catch { /* UI preference storage is optional. */ }
    applyTheme(next);
  }, []);

  useEffect(() => {
    applyTheme(theme);
    const media = window.matchMedia?.("(prefers-color-scheme: dark)");
    if (!media) return;
    const update = () => { if (theme === "system") applyTheme(theme); };
    media.addEventListener?.("change", update);
    return () => media.removeEventListener?.("change", update);
  }, [theme]);

  const value = useMemo(() => ({ theme, setTheme }), [setTheme, theme]);
  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export function useTheme() {
  const context = useContext(ThemeContext);
  return context ?? { theme: "system" as ThemeSetting, setTheme: () => undefined };
}
