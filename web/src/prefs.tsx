import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { messagesFor, type Locale, type Messages } from "./i18n";
import { setApiLocale } from "./api";

export type Theme = "dark" | "light";

type Prefs = {
  locale: Locale;
  setLocale: (locale: Locale) => void;
  theme: Theme;
  setTheme: (theme: Theme) => void;
  t: Messages;
};

const PrefsContext = createContext<Prefs | null>(null);

function storedLocale(): Locale {
  const value = localStorage.getItem("arquilab.locale");
  return value === "en" ? "en" : "es";
}

function storedTheme(): Theme {
  return localStorage.getItem("arquilab.theme") === "light" ? "light" : "dark";
}

export function PrefsProvider({ children }: { children: ReactNode }) {
  const [locale, setLocale] = useState<Locale>(storedLocale);
  const [theme, setTheme] = useState<Theme>(storedTheme);
  const t = useMemo(() => messagesFor(locale), [locale]);

  setApiLocale(locale);

  useEffect(() => {
    localStorage.setItem("arquilab.locale", locale);
    document.documentElement.lang = locale;
  }, [locale]);

  useEffect(() => {
    localStorage.setItem("arquilab.theme", theme);
    document.documentElement.dataset.theme = theme;
  }, [theme]);

  const value = useMemo(() => ({ locale, setLocale, theme, setTheme, t }), [locale, theme, t]);
  return <PrefsContext.Provider value={value}>{children}</PrefsContext.Provider>;
}

export function usePrefs() {
  const value = useContext(PrefsContext);
  if (!value) throw new Error("usePrefs");
  return value;
}
