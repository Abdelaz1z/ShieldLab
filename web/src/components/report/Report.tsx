"use client";

// The printable report: an on-screen preview that prints as A4 (Save as PDF). The browser does
// the PDF, so Arabic is shaped correctly, the text stays selectable and nothing is uploaded.
import { useEffect, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { LogoMark } from "@/components/Logo";
import { useLang } from "@/lib/i18n";

const FIELDS = ["project", "reference", "prepared", "reviewer"] as const;
type Identity = Record<(typeof FIELDS)[number], string>;
const EMPTY: Identity = { project: "", reference: "", prepared: "", reviewer: "" };
const STORE = "sl_report";

function stamp(d: Date) {
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
}

export function ReportButton({ onClick, disabled }: { onClick: () => void; disabled?: boolean }) {
  const { t } = useLang();
  return (
    <button onClick={onClick} disabled={disabled} data-testid="open-report"
      className="h-[42px] rounded-full bg-teal px-4 text-sm font-medium text-white hover:bg-teal-2 disabled:opacity-50">
      {t("rep_open")}
    </button>
  );
}

export function Report({ title, subtitle, build, link, onClose, children }: {
  title: string; subtitle: string; build: string; link: string; onClose: () => void; children: ReactNode;
}) {
  const { t, lang, setLang } = useLang();
  const [id, setId] = useState<Identity>(EMPTY);
  const [now] = useState(() => new Date());
  const [inApp, setInApp] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const close = useRef(onClose);
  close.current = onClose;

  useEffect(() => {
    try {
      setId({ ...EMPTY, ...JSON.parse(window.localStorage.getItem(STORE) ?? "{}") });
    } catch { /* unreadable storage: start empty */ }
    // Browsers embedded in social apps have no print window.
    setInApp(/LinkedInApp|FBAN|FBAV|Instagram|Twitter/i.test(navigator.userAgent) || typeof window.print !== "function");
    const before = document.activeElement as HTMLElement | null;
    document.body.classList.add("report-open");
    root.current?.focus();
    const key = (e: KeyboardEvent) => e.key === "Escape" && close.current();
    window.addEventListener("keydown", key);
    return () => {
      document.body.classList.remove("report-open");
      window.removeEventListener("keydown", key);
      before?.focus?.();
    };
  }, []);

  // Browsers name the PDF after the page title.
  useEffect(() => {
    const old = document.title;
    document.title = ["ShieldLab", id.reference || id.project || title, stamp(now).slice(0, 10)].join(" - ").replace(/[\\/:*?"<>|]/g, " ");
    return () => { document.title = old; };
  }, [id.reference, id.project, title, now]);

  const edit = (k: keyof Identity, v: string) => {
    const next = { ...id, [k]: v };
    setId(next);
    try { window.localStorage.setItem(STORE, JSON.stringify(next)); } catch { /* private mode */ }
  };

  return createPortal(
    <div ref={root} tabIndex={-1} role="dialog" aria-modal="true" aria-label={title} data-testid="report"
      className="report-root fixed inset-0 z-50 overflow-auto bg-[#dfe7ee] outline-none">
      <div className="no-print sticky top-0 z-10 border-b border-line bg-white/95 backdrop-blur">
        <div className="mx-auto max-w-[860px] px-4 py-3">
          <div className="flex flex-wrap items-center gap-2">
            <strong className="me-auto">{t("rep_preview")}</strong>
            <button onClick={() => setLang(lang === "en" ? "ar" : "en")} className="h-10 rounded-full border border-line px-4 text-sm hover:bg-mist">
              {lang === "en" ? "العربية" : "English"}
            </button>
            <button onClick={onClose} className="h-10 rounded-full border border-line px-4 text-sm hover:bg-mist">{t("rep_close")}</button>
            <button onClick={() => window.print()} data-testid="print-report"
              className="h-10 rounded-full bg-teal px-5 text-sm font-semibold text-white hover:bg-teal-2">{t("rep_save")}</button>
          </div>
          <p className={`mt-2 text-xs ${inApp ? "rounded-lg bg-review-bg px-3 py-2 text-navy" : "text-muted"}`}>
            {t(inApp ? "rep_in_app" : "rep_hint")}
          </p>
        </div>
      </div>
      <div className="no-print mx-auto mt-4 grid max-w-[860px] gap-3 px-4 sm:grid-cols-2">
        {FIELDS.map((k) => (
          <label key={k} className="block">
            <span className="label">{t(`rep_${k}`)}</span>
            <input className="field" value={id[k]} maxLength={120} placeholder={t(`rep_${k}_ph`)} onChange={(e) => edit(k, e.target.value)} />
          </label>
        ))}
        <p className="text-xs text-muted sm:col-span-2">{t("rep_local")}</p>
      </div>

      <article className="report-page mx-auto my-4 max-w-[860px] bg-white p-5 text-[13px] leading-relaxed text-navy shadow-[0_8px_30px_rgba(16,42,67,0.15)] sm:p-10">
        <header className="flex items-start justify-between gap-6 border-b-2 border-navy pb-4">
          <div className="flex items-center gap-3">
            <LogoMark className="h-11 w-11 shrink-0" />
            <div>
              <h1 className="text-xl font-bold leading-tight">{title}</h1>
              <p className="text-muted">{subtitle}</p>
            </div>
          </div>
          <div className="shrink-0 text-end text-[11px] text-muted">
            <div className="font-semibold text-navy">ShieldLab</div>
            <div><span className="num">{stamp(now)}</span></div>
            <div>{t("rep_build")} <span className="num">{build}</span></div>
          </div>
        </header>
        <div className="mt-4 grid grid-cols-1 gap-x-6 gap-y-1 sm:grid-cols-2 print:grid-cols-2">
          {FIELDS.map((k) => (
            <div key={k} className="flex gap-2 border-b border-line py-1">
              <span className="shrink-0 text-muted">{t(`rep_${k}`)}:</span>
              <bdi className="min-w-0 break-words font-medium">{id[k] || "—"}</bdi>
            </div>
          ))}
        </div>
        {children}
        <section className="report-block mt-6">
          <div className="grid grid-cols-2 gap-8">
            {(["prepared", "reviewer"] as const).map((k) => (
              <div key={k}>
                <div className="font-semibold">{t(`rep_${k}`)}</div>
                <div><bdi>{id[k] || "\u00a0"}</bdi></div>
                <div className="mt-8 flex justify-between border-t border-navy pt-1 text-[11px] text-muted">
                  <span>{t("rep_signature")}</span><span className="pe-12">{t("rep_date")}</span>
                </div>
              </div>
            ))}
          </div>
          <p className="mt-5 rounded-lg bg-mist p-3 text-[11px] text-navy-3">
            {t("disclaimer")}{" "}
            <a href={link} className="font-medium text-teal underline">{t("rep_link")}</a>
          </p>
        </section>
      </article>
    </div>,
    document.body,
  );
}

const TONE = {
  PASS: "border-teal bg-pass-bg text-teal",
  REVIEW: "border-review bg-review-bg text-review",
  FAIL: "border-fail bg-fail-bg text-fail",
} as const;

export function ReportVerdict({ status, text, facts }: {
  status: keyof typeof TONE; text: string; facts: [string, ReactNode][];
}) {
  const { t } = useLang();
  return (
    <section data-testid="report-verdict" data-status={status} className={`report-block mt-5 rounded-lg border-s-[6px] p-4 ${TONE[status]}`}>
      <div className="text-lg font-bold">{t(`status_${status}`)}</div>
      <p className="text-navy-3">{text}</p>
      <div className="mt-3 grid grid-cols-3 gap-4 text-navy">
        {facts.map(([k, v]) => (
          <div key={k}>
            <div className="text-[11px] text-muted">{k}</div>
            <div className="text-base font-semibold">{v}</div>
          </div>
        ))}
      </div>
    </section>
  );
}

export function Block({ title, children, flow }: { title: string; children: ReactNode; flow?: boolean }) {
  return (
    <section className={`mt-5 ${flow ? "" : "report-block"}`}>
      <h2 className="report-heading mb-2 border-b border-line pb-1 text-sm font-bold">{title}</h2>
      {children}
    </section>
  );
}

export function Pairs({ rows }: { rows: [string, ReactNode][] }) {
  return (
    <dl className="grid grid-cols-1 gap-x-8 sm:grid-cols-2 print:grid-cols-2">
      {rows.map(([k, v]) => (
        <div key={k} className="flex items-baseline justify-between gap-3 border-b border-line/70 py-1">
          <dt className="text-muted">{k}</dt>
          <dd className="text-end font-medium">{v}</dd>
        </div>
      ))}
    </dl>
  );
}

/** First column at the start edge, the rest at the end unless listed in `start`. */
export function Table({ head, rows, start = [] }: { head: ReactNode[]; rows: ReactNode[][]; start?: number[] }) {
  const side = (i: number) => (i === 0 || start.includes(i) ? "text-start" : "text-end");
  return (
    <div className="overflow-x-auto print:overflow-visible">
      <table className="w-full min-w-[540px] border-collapse text-[12px] print:min-w-0">
        <thead>
          <tr className="bg-mist text-[11px] text-navy-3">
            {head.map((h, i) => <th key={i} className={`px-2 py-1.5 font-semibold ${side(i)}`}>{h}</th>)}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, j) => (
            <tr key={j} className="border-b border-line">
              {r.map((c, i) => <td key={i} className={`px-2 py-1.5 align-top ${side(i)}`}>{c}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Engine text (notes, citations) is English in both languages. */
export function EnglishList({ items, ordered }: { items: ReactNode[]; ordered?: boolean }) {
  const List = ordered ? "ol" : "ul";
  return (
    <List dir="ltr" className={`space-y-1 ps-5 text-start text-[11px] text-navy-3 ${ordered ? "list-decimal" : "list-disc"}`}>
      {items.map((x, i) => <li key={i} className="break-inside-avoid break-words">{x}</li>)}
    </List>
  );
}
