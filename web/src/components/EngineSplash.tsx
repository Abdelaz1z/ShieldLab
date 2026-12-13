"use client";

import { LogoMark } from "@/components/Logo";
import { useLang } from "@/lib/i18n";

export function EngineSplash({ error }: { error?: string }) {
  const { t } = useLang();
  return (
    <div className="grid min-h-[70vh] place-items-center px-5">
      <div className="max-w-md text-center">
        <div className="relative mx-auto h-20 w-20">
          {!error && <span className="absolute inset-0 animate-ping rounded-full bg-sky/40" />}
          <span className="relative grid h-20 w-20 place-items-center rounded-full bg-white shadow-lg">
            <LogoMark className="h-11 w-11" />
          </span>
        </div>
        <h1 className="mt-6 text-xl font-semibold">{error ? t("engine_error") : t("engine_loading")}</h1>
        <p className="mt-2 text-sm text-muted">{error ?? t("engine_loading_sub")}</p>
      </div>
    </div>
  );
}
