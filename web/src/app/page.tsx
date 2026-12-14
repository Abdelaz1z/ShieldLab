"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useEffect } from "react";
import { useLang } from "@/lib/i18n";
import { preloadEngine } from "@/lib/engine";
import { STATUS } from "@/components/Room3D";

const Room3D = dynamic(() => import("@/components/Room3D"), {
  ssr: false,
  loading: () => <div className="h-full w-full animate-pulse rounded-3xl bg-white/5" />,
});

function Arrow() {
  return (
    <svg viewBox="0 0 20 20" className="h-4 w-4 rtl:-scale-x-100" fill="none" stroke="currentColor" strokeWidth="2">
      <path d="M4 10h12M11 5l5 5-5 5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function StatusShape({ kind }: { kind: "pass" | "review" | "fail" | "ne" }) {
  const c = kind === "ne" ? "#52667a" : STATUS[kind];
  return (
    <svg viewBox="0 0 24 24" className="h-6 w-6" aria-hidden>
      {kind === "pass" && <><circle cx="12" cy="12" r="10" fill={c} /><path d="m7 12 3.5 3.5L17 9" stroke="#fff" strokeWidth="2.4" fill="none" strokeLinecap="round" /></>}
      {kind === "review" && <><path d="M12 2 22 20H2Z" fill={c} /><path d="M12 9v5M12 16.5v.5" stroke="#fff" strokeWidth="2.4" strokeLinecap="round" /></>}
      {kind === "fail" && <><rect x="2" y="2" width="20" height="20" rx="4" fill={c} /><path d="m8 8 8 8M16 8l-8 8" stroke="#fff" strokeWidth="2.4" strokeLinecap="round" /></>}
      {kind === "ne" && <><circle cx="12" cy="12" r="9" fill="none" stroke={c} strokeWidth="2.4" strokeDasharray="4 3" /></>}
    </svg>
  );
}

const strip = (s: string) => s.replace(/^\d+\s*—\s*/, "");

export default function Home() {
  const { t, home: h, lang } = useLang();
  useEffect(() => {
    // Start the Python engine in the background so the calculator opens warm.
    const id = window.setTimeout(preloadEngine, 2500);
    return () => window.clearTimeout(id);
  }, []);

  const stats = [
    { v: "16", l: t("stat_modalities") },
    { v: "10", l: t("stat_materials") },
    { v: t("stat_frameworks_v"), l: t("stat_frameworks") },
    { v: "1034 mm", l: t("stat_validated"), s: lang === "ar" ? "مقابل 1033 mm منشورة" : "vs 1033 mm published" },
  ];

  return (
    <>
      {/* HERO */}
      <section className="blueprint relative overflow-hidden text-white">
        <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(60%_60%_at_75%_45%,rgba(11,114,133,0.35),transparent_70%)]" />
        <div className="relative mx-auto grid max-w-7xl items-center gap-10 px-5 pb-16 pt-32 lg:grid-cols-[1.05fr_1fr] lg:pb-24 lg:pt-36">
          <div className="rise">
            <span className="inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/5 px-3 py-1 text-xs text-sky">
              <span className="h-1.5 w-1.5 rounded-full bg-sky shadow-[0_0_8px_#9bd8de]" />
              {t("hero_badge")}
            </span>
            <h1 className="mt-6 text-4xl font-semibold leading-[1.08] tracking-tight sm:text-5xl lg:text-6xl">
              {t("hero_title_a")}
              <br />
              <span className="bg-gradient-to-r from-sky to-[#5fc3cf] bg-clip-text text-transparent">{t("hero_title_b")}</span>
            </h1>
            <p className="mt-6 max-w-xl text-lg leading-relaxed text-white/75">{t("hero_lede")}</p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link
                href="/calculator/"
                className="inline-flex items-center gap-2 rounded-full bg-teal px-6 py-3 font-medium text-white shadow-[0_8px_30px_rgba(11,114,133,0.45)] transition hover:bg-teal-2"
              >
                {t("open_calculator")} <Arrow />
              </Link>
              <Link href="/room/" className="inline-flex items-center gap-2 rounded-full border border-white/25 px-6 py-3 font-medium hover:bg-white/10">
                {t("hero_cta_secondary")}
              </Link>
            </div>
          </div>

          <div id="room" className="rise relative h-[380px] scroll-mt-24 sm:h-[460px] lg:h-[540px]" style={{ animationDelay: ".15s" }}>
            <div className="absolute inset-0 rounded-3xl border border-white/10 bg-gradient-to-b from-white/[0.04] to-transparent" />
            <Room3D labels={{ window: h.p_n_window, door: h.p_e_door, duct: h.p_e_duct }} />
            <div className="pointer-events-none absolute inset-x-4 bottom-4 flex flex-wrap items-center justify-between gap-3 text-xs">
              <span className="rounded-full bg-ink/70 px-3 py-1.5 text-white/80 backdrop-blur">{t("room_caption")}</span>
              <span className="flex items-center gap-3 rounded-full bg-ink/70 px-3 py-1.5 backdrop-blur">
                {(["pass", "review", "fail"] as const).map((k) => (
                  <span key={k} className="flex items-center gap-1.5 text-white/85">
                    <span className="h-2 w-2 rounded-full" style={{ background: STATUS[k] }} />
                    {t(`legend_${k}`)}
                  </span>
                ))}
                <span className="hidden items-center gap-1.5 text-white/85 sm:flex">
                  <span className="h-2 w-8 rounded-full bg-gradient-to-r from-[#103a57] via-teal to-[#fff4d6]" />
                  {t("dose_field")}
                </span>
              </span>
            </div>
          </div>
        </div>

        {/* stats */}
        <div className="relative border-t border-white/10 bg-ink/60">
          <div className="mx-auto grid max-w-7xl grid-cols-2 divide-white/10 px-5 md:grid-cols-4 md:divide-x rtl:md:divide-x-reverse">
            {stats.map((s) => (
              <div key={s.l} className="px-2 py-6 md:px-6">
                <div className={`${/^[\d\s.,a-z]+$/.test(s.v) ? "num" : ""} text-2xl font-semibold text-white md:text-3xl`}>{s.v}</div>
                <div className="mt-1 text-sm text-white/60">{s.l}</div>
                {s.s && <div className="mt-0.5 text-xs text-sky/80">{s.s}</div>}
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* TIERS */}
      <section className="mx-auto max-w-7xl px-5 py-20 lg:py-28">
        <div className="kicker">{t("tiers_kicker")}</div>
        <h2 className="mt-3 max-w-3xl text-3xl font-semibold tracking-tight sm:text-4xl">{t("tiers_h")}</h2>
        <div className="mt-10 grid gap-6 lg:grid-cols-2">
          <Link href="/calculator/" className="group relative overflow-hidden rounded-3xl border border-line bg-white p-8 shadow-sm transition hover:-translate-y-0.5 hover:shadow-xl">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-pass-bg px-3 py-1 text-xs font-semibold text-teal">
              <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-teal" /> {t("tier_a_tag")}
            </span>
            <h3 className="mt-5 text-2xl font-semibold">{t("tier_a_h")}</h3>
            <p className="mt-3 leading-relaxed text-muted">{t("tier_a_p")}</p>
            <ul className="mt-5 space-y-2 text-sm">
              {(h.barrier_li as string[]).map((li) => (
                <li key={li} className="flex gap-2"><span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-teal" />{li}</li>
              ))}
            </ul>
            <span className="mt-7 inline-flex items-center gap-2 font-medium text-teal">
              {t("open_calculator")} <Arrow />
            </span>
            <MiniStack />
          </Link>
          <div className="relative overflow-hidden rounded-3xl border border-navy bg-navy p-8 text-white">
            <div className="blueprint absolute inset-0 opacity-60" />
            <div className="relative">
              <span className="inline-flex rounded-full bg-white/10 px-3 py-1 text-xs font-semibold text-sky">{t("tier_b_tag")}</span>
              <h3 className="mt-5 text-2xl font-semibold">{t("tier_b_h")}</h3>
              <p className="mt-3 leading-relaxed text-white/70">{t("tier_b_p")}</p>
              <ul className="mt-5 space-y-2 text-sm text-white/85">
                {(h.room_li as string[]).map((li) => (
                  <li key={li} className="flex gap-2"><span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-sky" />{li}</li>
                ))}
              </ul>
              <Link href="/room/" className="mt-7 inline-flex items-center gap-2 font-medium text-sky">
                {t("room_open")} <Arrow />
              </Link>
            </div>
          </div>
        </div>
      </section>

      {/* HOW */}
      <section className="bg-mist">
        <div className="mx-auto max-w-7xl px-5 py-20 lg:py-24">
          <div className="kicker">{t("how_kicker")}</div>
          <h2 className="mt-3 max-w-3xl text-3xl font-semibold tracking-tight sm:text-4xl">{t("how_h")}</h2>
          <ol className="mt-10 grid gap-6 md:grid-cols-3">
            {[1, 2, 3].map((n) => (
              <li key={n} className="rounded-2xl border border-line bg-white p-6">
                <span className="num grid h-10 w-10 place-items-center rounded-xl bg-navy text-sm font-semibold text-white">0{n}</span>
                <h3 className="mt-5 text-lg font-semibold">{t(`how_${n}_h`)}</h3>
                <p className="mt-2 text-muted">{t(`how_${n}_p`)}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>

      {/* HONEST RESULTS */}
      <section className="mx-auto max-w-7xl px-5 py-20 lg:py-28">
        <div className="kicker">{strip(h.s2)}</div>
        <h2 className="mt-3 text-3xl font-semibold tracking-tight sm:text-4xl">{h.s2_h}</h2>
        <p className="mt-4 max-w-3xl text-lg text-muted">{h.s2_p}</p>
        <div className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {([
            ["pass", h.st_pass, h.st_pass_p, "bg-pass-bg"],
            ["review", h.st_review, h.st_review_p, "bg-review-bg"],
            ["fail", h.st_fail, h.st_fail_p, "bg-fail-bg"],
            ["ne", h.st_ne, h.st_ne_p, "bg-mist"],
          ] as const).map(([k, title, p, bg]) => (
            <div key={k} className={`rounded-2xl p-6 ${bg}`}>
              <StatusShape kind={k} />
              <div className="mt-4 font-semibold tracking-wide">{title}</div>
              <p className="mt-2 text-sm leading-relaxed text-navy-3">{p}</p>
            </div>
          ))}
        </div>
      </section>

      {/* METHODS */}
      <section id="methods" className="scroll-mt-20 bg-navy text-white">
        <div className="mx-auto max-w-7xl px-5 py-20 lg:py-24">
          <div className="kicker !text-sky">{strip(h.s3)}</div>
          <h2 className="mt-3 text-3xl font-semibold tracking-tight sm:text-4xl">{h.s3_h}</h2>
          <div className="mt-10 overflow-x-auto rounded-2xl border border-white/10">
            <table className="w-full min-w-[640px] text-start text-sm">
              <thead className="bg-white/5 text-white/60">
                <tr>
                  <th className="px-5 py-3 text-start font-medium">{h.th_mod}</th>
                  <th className="px-5 py-3 text-start font-medium">{h.th_model}</th>
                  <th className="px-5 py-3 text-start font-medium">{h.th_src}</th>
                </tr>
              </thead>
              <tbody>
                {(h.m_rows as string[][]).map((r) => (
                  <tr key={r[0]} className="border-t border-white/10">
                    <td className="px-5 py-4 font-medium">{r[0]}</td>
                    <td className="px-5 py-4 text-white/75">{r[1]}</td>
                    <td className="num px-5 py-4 text-sky">{r[2]}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </section>

      {/* SCOPE */}
      <section id="scope" className="mx-auto max-w-7xl scroll-mt-20 px-5 py-20 lg:py-24">
        <div className="kicker">{strip(h.s5)}</div>
        <h2 className="mt-3 text-3xl font-semibold tracking-tight sm:text-4xl">{h.s5_h}</h2>
        <div className="mt-10 grid gap-6 md:grid-cols-3">
          {(h.scope as string[][]).map(([title, p]) => (
            <div key={title} className="border-s-2 border-teal ps-5">
              <h3 className="font-semibold">{title}</h3>
              <p className="mt-2 text-muted">{p}</p>
            </div>
          ))}
        </div>
      </section>

      {/* CTA */}
      <section className="px-5 pb-20">
        <div className="blueprint relative mx-auto max-w-7xl overflow-hidden rounded-3xl px-8 py-14 text-white md:px-14">
          <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(50%_80%_at_85%_50%,rgba(11,114,133,0.45),transparent_70%)]" />
          <div className="relative grid items-center gap-8 md:grid-cols-[1.5fr_auto]">
            <div>
              <h2 className="text-3xl font-semibold tracking-tight">{t("feedback_h")}</h2>
              <p className="mt-3 max-w-2xl text-white/75">{t("feedback_p")}</p>
            </div>
            <div className="flex flex-wrap gap-3">
              <Link href="/feedback/" className="inline-flex items-center justify-center gap-2 rounded-full bg-white px-6 py-3 font-medium text-navy hover:bg-sky">
                {t("fb_cta_button")} <Arrow />
              </Link>
              <Link href="/calculator/" className="inline-flex items-center justify-center gap-2 rounded-full border border-white/30 px-6 py-3 font-medium text-white hover:bg-white/10">
                {t("open_calculator")}
              </Link>
            </div>
          </div>
        </div>
      </section>
    </>
  );
}

/** Decorative barrier cross-section on the analytical card. */
function MiniStack() {
  return (
    <svg viewBox="0 0 220 120" className="pointer-events-none absolute end-6 top-6 hidden w-36 opacity-90 sm:block" aria-hidden>
      <rect x="70" y="10" width="46" height="100" fill="#d9e2ec" />
      <rect x="116" y="10" width="10" height="100" fill="#334e68" />
      <rect x="126" y="10" width="20" height="100" fill="#bcccdc" />
      <path d="M0 22 C 40 22, 60 24, 70 28 S 110 70, 116 78 S 140 98, 220 100" stroke="#0b7285" strokeWidth="3" fill="none" />
      <circle cx="10" cy="22" r="5" fill="#0b7285" />
    </svg>
  );
}
