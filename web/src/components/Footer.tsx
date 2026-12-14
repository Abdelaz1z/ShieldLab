"use client";

import Link from "next/link";
import { LogoMark } from "./Logo";
import { useLang } from "@/lib/i18n";

export function Footer() {
  const { t, home } = useLang();
  return (
    <footer className="border-t border-line bg-mist">
      <div className="mx-auto grid max-w-7xl gap-8 px-5 py-10 md:grid-cols-[1.4fr_1fr]">
        <div>
          <div className="flex items-center gap-2.5 font-semibold">
            <LogoMark className="h-7 w-7" /> ShieldLab
          </div>
          <p className="mt-3 max-w-md text-sm text-muted">{home.footer_tag}</p>
          <p className="mt-4 max-w-xl text-xs leading-relaxed text-muted">{t("disclaimer")}</p>
        </div>
        <div className="flex flex-wrap items-start gap-x-6 gap-y-2 text-sm md:justify-end">
          <Link href="/calculator/" className="hover:text-teal">{t("nav_calculator")}</Link>
          <Link href="/room/" className="hover:text-teal">{t("nav_room_designer")}</Link>
          <Link href="/feedback/" className="hover:text-teal">{t("nav_feedback")}</Link>
          <Link href="/#methods" className="hover:text-teal">{home.footer_refs}</Link>
          <Link href="/#scope" className="hover:text-teal">{home.footer_scope}</Link>
          <span className="text-muted">{home.footer_licence}</span>
        </div>
      </div>
    </footer>
  );
}
