"use client";

import { useLang } from "@/lib/i18n";
import { fmt, MATERIAL_COLORS, type Assessment, type Layer, type Option } from "./types";

export function Num({ v, digits }: { v: number | null | undefined; digits?: number }) {
  const s = fmt(v, digits);
  const m = s.match(/^(-?[\d.]+)e([+-]\d+)$/);
  if (!m) return <span className="num">{s}</span>;
  return (
    <span className="num">
      {m[1]}×10<sup>{Number(m[2])}</sup>
    </span>
  );
}

const TONE = {
  PASS: { bg: "bg-pass-bg", fg: "text-teal", ring: "ring-teal/20", bar: "#0b7285" },
  REVIEW: { bg: "bg-review-bg", fg: "text-review", ring: "ring-review/25", bar: "#c27c0e" },
  FAIL: { bg: "bg-fail-bg", fg: "text-fail", ring: "ring-fail/25", bar: "#c4342d" },
} as const;

function Shape({ status }: { status: keyof typeof TONE }) {
  return (
    <svg viewBox="0 0 24 24" className="h-9 w-9 shrink-0" aria-hidden>
      {status === "PASS" && <><circle cx="12" cy="12" r="11" fill="#0b7285" /><path d="m7 12 3.5 3.5L17 9" stroke="#fff" strokeWidth="2.4" fill="none" strokeLinecap="round" /></>}
      {status === "REVIEW" && <><path d="M12 1.5 23 21H1Z" fill="#c27c0e" /><path d="M12 9v5M12 16.8v.4" stroke="#fff" strokeWidth="2.4" strokeLinecap="round" /></>}
      {status === "FAIL" && <><rect x="1" y="1" width="22" height="22" rx="5" fill="#c4342d" /><path d="m8 8 8 8M16 8l-8 8" stroke="#fff" strokeWidth="2.4" strokeLinecap="round" /></>}
    </svg>
  );
}

/** Transmitted dose against goal/T on a log axis. */
function Gauge({ a }: { a: Assessment }) {
  const { t } = useLang();
  const r = a.result;
  const lo = Math.log10(r.goal_over_T) - 2;
  const hi = Math.log10(r.goal_over_T) + 2;
  const pos = (v: number) => (Math.min(hi, Math.max(lo, Math.log10(Math.max(v, 1e-30)))) - lo) / (hi - lo);
  const goalX = pos(r.goal_over_T) * 100;
  const doseX = pos(r.transmitted) * 100;
  return (
    <div className="mt-5" dir="ltr">
      <div className="relative h-3 rounded-full bg-gradient-to-r from-[#bfe5ea] via-[#ffe2a8] to-[#f6b9b5]">
        <div className="absolute inset-y-[-6px] w-0.5 bg-navy" style={{ left: `${goalX}%` }} />
        <div
          className="absolute top-1/2 h-5 w-5 -translate-x-1/2 -translate-y-1/2 rounded-full border-[3px] border-white shadow-md transition-all duration-500"
          style={{ left: `${doseX}%`, background: TONE[r.status].bar }}
        />
      </div>
      <div className="mt-2 flex justify-between text-[11px] text-muted">
        <span className="num">÷100</span>
        <span>{t("goal_t")}</span>
        <span className="num">×100</span>
      </div>
    </div>
  );
}

export function Verdict({ a }: { a: Assessment }) {
  const { t } = useLang();
  const r = a.result;
  const tone = TONE[r.status];
  return (
    <div data-testid="verdict" data-status={r.status} className={`rounded-2xl p-5 ring-1 ${tone.bg} ${tone.ring}`}>
      <div className="flex items-start gap-4">
        <Shape status={r.status} />
        <div>
          <div className={`text-xl font-bold tracking-wide ${tone.fg}`}>{t(`status_${r.status}`)}</div>
          <p className="mt-1 text-sm text-navy-3">{t(`status_${r.status}_p`)}</p>
        </div>
      </div>
      <div className="mt-5 grid grid-cols-3 gap-3">
        <div>
          <div className="text-[11px] text-muted">{t("transmitted")}</div>
          <div className="mt-0.5 text-lg font-semibold"><Num v={r.transmitted} /></div>
        </div>
        <div>
          <div className="text-[11px] text-muted">{t("goal_t")}</div>
          <div className="mt-0.5 text-lg font-semibold"><Num v={r.goal_over_T} /></div>
        </div>
        <div>
          <div className="text-[11px] text-muted">{t("margin")}</div>
          <div className={`mt-0.5 text-lg font-semibold ${tone.fg}`}>
            {r.margin === null ? "∞" : <>×<Num v={r.margin} digits={3} /></>}
          </div>
        </div>
      </div>
      <div className="num mt-1 text-[11px] text-muted">{a.unit}</div>
      <Gauge a={a} />
    </div>
  );
}

export function Metrics({ a }: { a: Assessment }) {
  const { t } = useLang();
  const r = a.result;
  const items = [
    [t("areal"), <><Num v={r.areal_density} /> <span className="text-xs text-muted">kg/m²</span></>],
    [t("pb_eq"), r.equivalents.lead !== undefined ? <><Num v={r.equivalents.lead} /> <span className="text-xs text-muted">mm</span></> : "—"],
    [t("concrete_eq"), r.equivalents.concrete !== undefined ? <><Num v={r.equivalents.concrete} /> <span className="text-xs text-muted">mm</span></> : "—"],
  ] as const;
  return (
    <div className="grid grid-cols-3 gap-3">
      {items.map(([k, v]) => (
        <div key={k} className="rounded-xl border border-line bg-white p-3">
          <div className="text-[11px] text-muted">{k}</div>
          <div className="mt-1 font-semibold">{v}</div>
        </div>
      ))}
    </div>
  );
}

/** Dose versus depth through the stack, layers drawn as bands, log y-axis. */
export function DepthChart({ a, layers }: { a: Assessment; layers: Layer[] }) {
  const { t, term } = useLang();
  const prof = a.profile;
  if (!prof.length) return null;
  const Wd = 560, Ht = 230, L = 46, R = 12, T = 14, B = 30;
  const total = prof[prof.length - 1][0];
  const goal = a.result.goal_over_T;
  const ys = prof.map((p) => p[1]).concat(goal).filter((v) => v > 0);
  const yMax = Math.ceil(Math.log10(Math.max(...ys)));
  const yMin = Math.floor(Math.log10(Math.min(...ys)));
  const span = Math.max(1, yMax - yMin);
  const X = (d: number) => L + (d / total) * (Wd - L - R);
  const Y = (v: number) => T + ((yMax - Math.log10(Math.max(v, 10 ** yMin))) / span) * (Ht - T - B);
  const path = prof.map((p, i) => `${i ? "L" : "M"}${X(p[0]).toFixed(1)},${Y(p[1]).toFixed(1)}`).join(" ");
  let acc = 0;
  const bands = layers.filter((l) => l.thickness > 0).map((l) => {
    const x0 = X(acc);
    acc += l.thickness;
    return { ...l, x0, x1: X(acc) };
  });
  const decades = Array.from({ length: span + 1 }, (_, i) => yMax - i);
  const step = span > 6 ? 2 : 1;
  const status = a.result.status;
  const stroke = status === "PASS" ? "#0b7285" : status === "REVIEW" ? "#c27c0e" : "#c4342d";
  return (
    <div className="rounded-2xl border border-line bg-white p-4">
      <div className="mb-2 flex items-baseline justify-between">
        <h3 className="text-sm font-semibold">{t("dose_vs_depth")}</h3>
        <span className="num text-[11px] text-muted">{a.unit}</span>
      </div>
      <svg viewBox={`0 0 ${Wd} ${Ht}`} className="w-full" style={{ direction: "ltr" }} role="img" aria-label={t("dose_vs_depth")}>
        {bands.map((b) => (
          <g key={b.id}>
            <rect x={b.x0} y={T} width={Math.max(0, b.x1 - b.x0)} height={Ht - T - B} fill={MATERIAL_COLORS[b.material] ?? "#d9e2ec"} opacity={0.45} />
            {b.x1 - b.x0 > 42 && (
              <text x={(b.x0 + b.x1) / 2} y={T + 14} textAnchor="middle" fontSize="10" fill="#334e68">{term(b.material)}</text>
            )}
          </g>
        ))}
        {decades.filter((_, i) => i % step === 0).map((d) => (
          <g key={d}>
            <line x1={L} x2={Wd - R} y1={Y(10 ** d)} y2={Y(10 ** d)} stroke="#d9e2ec" strokeDasharray="2 4" />
            <text x={L - 6} y={Y(10 ** d) + 3} textAnchor="end" fontSize="10" fill="#52667a" fontFamily="var(--font-mono)">1e{d}</text>
          </g>
        ))}
        <line x1={L} x2={Wd - R} y1={Y(goal)} y2={Y(goal)} stroke="#102a43" strokeWidth="1.5" strokeDasharray="6 4" />
        <text x={Wd - R - 4} y={Y(goal) - 5} textAnchor="end" fontSize="10" fontWeight="600" fill="#102a43">{t("goal_t")}</text>
        <path d={path} fill="none" stroke={stroke} strokeWidth="2.5" strokeLinejoin="round" />
        <circle cx={X(total)} cy={Y(prof[prof.length - 1][1])} r="4.5" fill={stroke} stroke="#fff" strokeWidth="2" />
        <line x1={L} x2={Wd - R} y1={Ht - B} y2={Ht - B} stroke="#9fb3c8" />
        {[0, 0.25, 0.5, 0.75, 1].map((f) => (
          <text key={f} x={X(total * f)} y={Ht - B + 16} textAnchor="middle" fontSize="10" fill="#52667a" fontFamily="var(--font-mono)">
            {Math.round(total * f)}
          </text>
        ))}
      </svg>
      <div className="mt-1 text-center text-[11px] text-muted">{t("depth_mm")}</div>
    </div>
  );
}

export function Components({ a }: { a: Assessment }) {
  const { t, term } = useLang();
  return (
    <div className="rounded-2xl border border-line bg-white p-4">
      <h3 className="mb-3 text-sm font-semibold">{t("components_h")}</h3>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="text-[11px] text-muted">
            <tr>
              <th className="pb-2 text-start font-medium"></th>
              <th className="pb-2 text-end font-medium">{t("comp_unshielded")}</th>
              <th className="pb-2 text-end font-medium">{t("comp_transmission")}</th>
              <th className="pb-2 text-end font-medium">{t("comp_transmitted")}</th>
            </tr>
          </thead>
          <tbody>
            {a.result.components.map((c) => (
              <tr key={c.name} className="border-t border-line">
                <td className="py-2 font-medium capitalize">{t(`comp_${c.name}`) === `comp_${c.name}` ? term(c.name) : t(`comp_${c.name}`)}</td>
                <td className="py-2 text-end"><Num v={c.unshielded} /></td>
                <td className="py-2 text-end"><Num v={c.transmission} /></td>
                <td className="py-2 text-end font-semibold"><Num v={c.transmitted} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function Options({ a, onUse, label }: { a: Assessment; onUse: (o: Option) => void; label: (k: string) => string }) {
  const { t, home } = useLang();
  return (
    <div className="rounded-2xl border border-line bg-white p-4">
      <h3 className="text-sm font-semibold">{t("options_h")}</h3>
      <p className="mt-1 text-xs text-muted">{t("options_sub")}</p>
      <div className="mt-3 overflow-x-auto">
        <table className="w-full min-w-[520px] text-sm">
          <thead className="text-[11px] text-muted">
            <tr>
              <th className="pb-2 text-start font-medium">{t("col_material")}</th>
              <th className="pb-2 text-end font-medium">{t("col_build")}</th>
              <th className="pb-2 text-end font-medium">{t("col_cost")}</th>
              <th className="pb-2 text-end font-medium">{t("col_load")}</th>
              <th className="pb-2"></th>
            </tr>
          </thead>
          <tbody>
            {a.options.map((o) => (
              <tr key={o.material} className="border-t border-line align-middle">
                <td className="py-2.5">
                  <div className="flex items-center gap-2">
                    <span className="h-3 w-3 shrink-0 rounded-sm border border-black/10" style={{ background: MATERIAL_COLORS[o.material] }} />
                    <span className="font-medium">{label(o.material)}</span>
                  </div>
                  <div className="mt-1 flex flex-wrap gap-1">
                    {o.cheapest && <Tag>{t("best_cheapest")}</Tag>}
                    {o.lightest && <Tag>{t("best_lightest")}</Tag>}
                    {o.thinnest && <Tag>{t("best_thinnest")}</Tag>}
                    {o.review && <Tag tone="review">{home.tag_review}</Tag>}
                  </div>
                </td>
                {o.already_met ? (
                  <td colSpan={3} className="py-2.5 text-end text-muted">{t("not_needed")}</td>
                ) : !o.feasible ? (
                  <td colSpan={3} className="py-2.5 text-end text-muted"><span className="num">&gt;{o.preferred_mm} mm</span> · {t("cannot_meet")}</td>
                ) : (
                  <>
                    <td className="num py-2.5 text-end font-semibold">{o.preferred_mm} mm</td>
                    <td className="num py-2.5 text-end">${Math.round(o.cost).toLocaleString()}</td>
                    <td className="num py-2.5 text-end">{Math.round(o.weight).toLocaleString()} kg/m²</td>
                  </>
                )}
                <td className="py-2.5 text-end">
                  {o.feasible && !o.already_met && (
                    <button onClick={() => onUse(o)} className="rounded-full border border-line px-3 py-1 text-xs font-medium hover:border-teal hover:text-teal">
                      {t("use_this")}
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function Tag({ children, tone }: { children: React.ReactNode; tone?: "review" }) {
  return (
    <span className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${tone === "review" ? "bg-review-bg text-review" : "bg-pass-bg text-teal"}`}>
      {children}
    </span>
  );
}

export function Notes({ a }: { a: Assessment }) {
  const { t } = useLang();
  const notes = a.result.notes;
  if (!notes.length) return null;
  return (
    <details className="group rounded-2xl border border-line bg-white p-4">
      <summary className="cursor-pointer list-none text-sm font-semibold">
        <span className="me-2 inline-block transition group-open:rotate-90 rtl:-scale-x-100">›</span>
        {t("notes_h")} <span className="num text-muted">({notes.length})</span>
      </summary>
      <ul className="mt-3 space-y-2 text-[13px] leading-relaxed text-navy-3" dir="ltr">
        {notes.map((n, i) => (
          <li key={i} className="border-s-2 border-line ps-3">{n}</li>
        ))}
      </ul>
      <p className="mt-3 text-[12px] text-muted" dir="ltr">{a.goal.basis}</p>
    </details>
  );
}
