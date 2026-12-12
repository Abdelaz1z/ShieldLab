"use client";

import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import generated from "@/i18n/generated.json";
import { WEB } from "@/i18n/web";

export type Lang = "en" | "ar";
type Dict = Record<string, string>;

const MESSAGES = { en: generated.en as Dict, ar: generated.ar as Dict };
const TERMS = generated.terms as Dict;
export const HOME = generated.home as unknown as Record<Lang, Record<string, any>>;

type Ctx = {
  lang: Lang;
  setLang: (l: Lang) => void;
  /** App message (shared with the Streamlit app) or a web-only string. */
  t: (key: string, params?: Record<string, string | number>) => string;
  /** Arabic display term for an English data value (materials, modalities...). */
  term: (value: string) => string;
  home: Record<string, any>;
  dir: "ltr" | "rtl";
};

const LangContext = createContext<Ctx | null>(null);

function format(text: string, params?: Record<string, string | number>) {
  if (!params) return text;
  return text.replace(/\{(\w+)\}/g, (_, k) => (k in params ? String(params[k]) : `{${k}}`));
}

export function LangProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>("en");

  useEffect(() => {
    const fromUrl = new URLSearchParams(window.location.search).get("lang");
    const stored = window.localStorage.getItem("sl_lang");
    const initial = (fromUrl || stored) === "ar" ? "ar" : "en";
    setLangState(initial);
  }, []);

  useEffect(() => {
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === "ar" ? "rtl" : "ltr";
  }, [lang]);

  const setLang = useCallback((l: Lang) => {
    setLangState(l);
    window.localStorage.setItem("sl_lang", l);
  }, []);

  const t = useCallback(
    (key: string, params?: Record<string, string | number>) => {
      const web = WEB[lang][key] ?? WEB.en[key];
      const text = web ?? MESSAGES[lang][key] ?? MESSAGES.en[key] ?? key;
      return format(text, params);
    },
    [lang],
  );
  const term = useCallback((v: string) => (lang === "ar" ? TERMS[v] ?? v : v), [lang]);

  return (
    <LangContext.Provider
      value={{ lang, setLang, t, term, home: HOME[lang], dir: lang === "ar" ? "rtl" : "ltr" }}
    >
      {children}
    </LangContext.Provider>
  );
}

export function useLang() {
  const ctx = useContext(LangContext);
  if (!ctx) throw new Error("useLang outside LangProvider");
  return ctx;
}
