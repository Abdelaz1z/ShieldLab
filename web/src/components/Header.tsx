"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { LogoMark } from "./Logo";
import { useLang } from "@/lib/i18n";

export function Header() {
  const { t, lang, setLang } = useLang();
  const path = usePathname();
  const home = path === "/";
  const [scrolled, setScrolled] = useState(false);
  useEffect(() => {
    const on = () => setScrolled(window.scrollY > 24);
    on();
    window.addEventListener("scroll", on, { passive: true });
    return () => window.removeEventListener("scroll", on);
  }, []);
  const dark = home && !scrolled;

  return (
    <header
      className={`sticky top-0 z-40 transition-colors duration-300 ${
        dark ? "bg-ink/0 text-white" : "bg-white/90 text-navy backdrop-blur border-b border-line"
      } ${home ? "-mb-[68px]" : ""}`}
    >
      <div className="mx-auto flex h-[68px] max-w-7xl items-center gap-6 px-5">
        <Link href="/" className="flex items-center gap-2.5 font-semibold tracking-tight">
          <span className={`grid h-9 w-9 place-items-center rounded-lg ${dark ? "bg-white" : "bg-mist"}`}>
            <LogoMark className="h-6 w-6" />
          </span>
          <span className="text-[17px]">ShieldLab</span>
        </Link>
        <nav className="ms-6 hidden items-center gap-6 text-sm md:flex">
          <Link href="/calculator/" className={`opacity-80 hover:opacity-100 ${path?.startsWith("/calculator") ? "opacity-100 font-medium" : ""}`}>
            {t("nav_calculator")}
          </Link>
          <Link href="/room/" className={`opacity-80 hover:opacity-100 ${path?.startsWith("/room") ? "opacity-100 font-medium" : ""}`}>{t("nav_room_designer")}</Link>
          <Link href="/#methods" className="opacity-80 hover:opacity-100">{t("nav_methods")}</Link>
          <Link href="/#scope" className="opacity-80 hover:opacity-100">{t("nav_scope")}</Link>
          <Link href="/feedback/" className={`opacity-80 hover:opacity-100 ${path?.startsWith("/feedback") ? "opacity-100 font-medium" : ""}`}>{t("nav_feedback")}</Link>
        </nav>
        <div className="ms-auto flex items-center gap-3">
          <button
            onClick={() => setLang(lang === "en" ? "ar" : "en")}
            className={`rounded-full border px-3 py-1.5 text-sm ${dark ? "border-white/30 hover:bg-white/10" : "border-line hover:bg-mist"}`}
            aria-label="Switch language"
          >
            {lang === "en" ? "العربية" : "English"}
          </button>
          <Link
            href="/calculator/"
            className="hidden rounded-full bg-teal px-4 py-2 text-sm font-medium text-white shadow-sm hover:bg-teal-2 sm:inline-block"
          >
            {t("open_calculator")}
          </Link>
        </div>
      </div>
    </header>
  );
}
