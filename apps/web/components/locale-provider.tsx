"use client";

import { createContext, useContext, useMemo, useState, type ReactNode } from "react";

import { dictionaries, type Dictionary, type Locale } from "@/lib/i18n";

type LocaleContextValue = {
  locale: Locale;
  copy: Dictionary;
  setLocale: (locale: Locale) => void;
  theme: "light" | "dark";
  setTheme: (theme: "light" | "dark") => void;
};

const LocaleContext = createContext<LocaleContextValue | null>(null);

export function LocaleProvider({ children }: { children: ReactNode }) {
  const [locale, setLocale] = useState<Locale>("id");
  const [theme, setTheme] = useState<"light" | "dark">("light");
  const value = useMemo(
    () => ({
      locale,
      copy: dictionaries[locale],
      setLocale,
      theme,
      setTheme,
    }),
    [locale, theme],
  );
  return <LocaleContext.Provider value={value}>{children}</LocaleContext.Provider>;
}

export function useLocale() {
  const value = useContext(LocaleContext);
  if (!value) {
    throw new Error("useLocale must be used within LocaleProvider");
  }
  return value;
}
