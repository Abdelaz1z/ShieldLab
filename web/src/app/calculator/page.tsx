"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { EngineSplash } from "@/components/EngineSplash";
import { useLang } from "@/lib/i18n";
import { call, useEngineStatus } from "@/lib/engine";
import { NumberField, Section, Segmented, SelectField } from "@/components/calc/fields";
import { Components, DepthChart, Metrics, Notes, Options, Verdict } from "@/components/calc/results";
import { ReportButton } from "@/components/report/Report";
import { CalcReport, type CalcSnapshot } from "@/components/report/CalcReport";
import { MATERIAL_COLORS, type Assessment, type Catalog, type Design, type Layer, type Modality } from "@/components/calc/types";

let layerSeq = 100;
const L = (material: string, thickness: number): Layer => ({ id: ++layerSeq, material, thickness });

function defaultInputs(m: Modality, cat: Catalog): Record<string, any> {
  switch (m.builder) {
    case "diagnostic":
      return {
        kvp: m.default_kvp, patients: m.default_patients, d_primary: m.default_d_primary,
        d_secondary: m.default_d_secondary, geometry: "leak_forward_back", include_primary: true,
      };
    case "ct": {
      const exam = (m.ct_exam_options as string[])[0];
      return { exams: [{ exam, dlp: cat.ct_dlp_defaults[exam] ?? m.default_dlp, exams: m.default_exams }], distance: m.default_d_secondary, kvp: 120 };
    }
    case "linac":
      return {
        energy: m.default_mv, workload: m.default_W, barrier_type: "primary", d_primary: m.default_d_primary,
        d_secondary: m.default_d_secondary, use_factor: m.default_U, imrt: 1, scatter_angle: 90,
      };
    default:
      return { activity: m.default_activity, distance: m.default_d, hours: m.default_hours };
  }
}

function defaultLayers(m: Modality): Layer[] {
  if (m.builder === "linac") return [L("concrete", 1200)];
  if (m.builder === "diagnostic") return [L("gypsum", 16), L("lead", 1)];
  return [L("concrete", 150)];
}

function initialDesign(cat: Catalog, key = "radiography"): Design {
  const m = cat.modalities.find((x) => x.key === key) ?? cat.modalities[0];
  return {
    modality: m.key, inputs: defaultInputs(m, cat), framework: "NCRP", area_type: "uncontrolled",
    occupancyIdx: 0, occupancy: cat.occupancy[0].T, custom_goal: null, layers: defaultLayers(m),
  };
}

function encode(d: Design) {
  const json = JSON.stringify({ ...d, layers: d.layers.map(({ material, thickness }) => [material, thickness]) });
  return btoa(unescape(encodeURIComponent(json))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}
function decode(s: string): Design | null {
  try {
    const raw = JSON.parse(decodeURIComponent(escape(atob(s.replace(/-/g, "+").replace(/_/g, "/")))));
    return { ...raw, layers: (raw.layers as [string, number][]).map(([m, t]) => L(m, t)) };
  } catch {
    return null;
  }
}

export default function CalculatorPage() {
  const { t, term, lang } = useLang();
  const engine = useEngineStatus();
  const [cat, setCat] = useState<Catalog>();
  const [design, setDesign] = useState<Design>();
  const [result, setResult] = useState<Assessment>();
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState(false);
  const [report, setReport] = useState<CalcSnapshot>();
  const runId = useRef(0);

  useEffect(() => {
    if (engine.status !== "ready") return;
    call<Catalog>("catalog").then((c) => {
      setCat(c);
      const fromHash = window.location.hash.startsWith("#d=") ? decode(window.location.hash.slice(3)) : null;
      setDesign(fromHash && c.modalities.some((m) => m.key === fromHash.modality) ? fromHash : initialDesign(c));
    });
  }, [engine.status]);

  // Recalculate (debounced, latest wins) and keep the shareable URL in step.
  useEffect(() => {
    if (!design) return;
    const id = ++runId.current;
    setBusy(true);
    const timer = window.setTimeout(() => {
      call<Assessment>("assess", {
        modality: design.modality, inputs: design.inputs, framework: design.framework,
        area_type: design.area_type, occupancy: design.occupancy, custom_goal: design.custom_goal,
        layers: design.layers.map(({ material, thickness }) => ({ material, thickness })),
      }).then((r) => {
        if (id !== runId.current) return;
        setResult(r);
        setBusy(false);
      });
      window.history.replaceState(null, "", `#d=${encode(design)}`);
    }, 120);
    return () => window.clearTimeout(timer);
  }, [design]);

  const modality = useMemo(() => cat?.modalities.find((m) => m.key === design?.modality), [cat, design?.modality]);
  const set = useCallback((patch: Partial<Design>) => setDesign((d) => (d ? { ...d, ...patch } : d)), []);
  const setInput = useCallback(
    (k: string, v: unknown) => setDesign((d) => (d ? { ...d, inputs: { ...d.inputs, [k]: v } } : d)),
    [],
  );
  const matLabel = useCallback(
    (k: string) => {
      const name = cat?.materials[k]?.name ?? k;
      return lang === "ar" ? (term(name) !== name ? term(name) : term(k)) : name;
    },
    [cat, lang, term],
  );

  if (engine.status !== "ready" || !cat || !design || !modality) {
    return <EngineSplash error={engine.status === "error" ? engine.error : undefined} />;
  }

  const allowed = result && !result.error ? result.materials : Object.keys(cat.materials).map((key) => ({ key, narrow_beam: false, point_kernel: false }));
  const mats = allowed.map((m) => ({
    value: m.key,
    label: matLabel(m.key) + (m.narrow_beam ? ` · ${t("narrow")}` : m.point_kernel ? ` · ${t("kernel")}` : ""),
  }));
  const i = design.inputs;
  const unit = result && !result.error ? result.goal.unit : "";

  const chooseModality = (key: string) => {
    const m = cat.modalities.find((x) => x.key === key)!;
    set({ modality: key, inputs: defaultInputs(m, cat), layers: defaultLayers(m) });
  };

  return (
    <div className="bg-mist/60">
      <div className="mx-auto max-w-7xl px-5 py-8 lg:py-10">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <div className="kicker">{t("tier_a_h")}</div>
            <h1 className="mt-2 text-3xl font-semibold tracking-tight">{t("calc_title")}</h1>
            <p className="mt-1 text-muted">{t("calc_sub")}</p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button onClick={() => setDesign(initialDesign(cat, design.modality))} className="rounded-full border border-line bg-white px-4 py-2 text-sm hover:border-navy-3">
              {t("reset")}
            </button>
            <button
              onClick={() => {
                navigator.clipboard?.writeText(window.location.href);
                setCopied(true);
                window.setTimeout(() => setCopied(false), 1800);
              }}
              className="rounded-full bg-navy px-4 py-2 text-sm font-medium text-white hover:bg-navy-2"
            >
              {copied ? `✓ ${t("copied")}` : t("share")}
            </button>
            <ReportButton
              disabled={busy || !result || !!result.error}
              onClick={() => result && setReport({ design, result, link: window.location.href })}
            />
          </div>
        </div>

        <div className="mt-8 grid grid-cols-[minmax(0,1fr)] gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.08fr)]">
          {/* INPUTS */}
          <div className="space-y-5">
            <Section n="01" title={t("step_facility")}>
              <div className="grid gap-4 sm:grid-cols-2">
                <SelectField
                  label={t("group")}
                  value={modality.group}
                  options={cat.groups.map((g) => ({ value: g, label: term(g) }))}
                  onChange={(g) => chooseModality(cat.modalities.find((m) => m.group === g)!.key)}
                />
                <SelectField
                  label={t("modality")}
                  value={design.modality}
                  options={cat.modalities.filter((m) => m.group === modality.group).map((m) => ({ value: m.key, label: term(m.label) }))}
                  onChange={chooseModality}
                />
              </div>
              {modality.note && <p className="rounded-xl bg-mist p-3 text-xs leading-relaxed text-navy-3">{term(modality.note)}</p>}
            </Section>

            <Section n="02" title={t("step_source")}>
              {modality.builder === "diagnostic" && (
                <div className="grid gap-4 sm:grid-cols-2">
                  <SelectField label={t("maximum_tube_potential")} value={i.kvp} options={cat.kvp_options.map((v) => ({ value: v, label: `\u2066${v} kVp\u2069` }))} onChange={(v) => setInput("kvp", v)} />
                  <NumberField label={t("patients_week")} value={i.patients} min={1} max={100000} onChange={(v) => setInput("patients", v)} />
                  <NumberField label={t("distance_source_primary")} value={i.d_primary} min={0.3} max={50} step={0.1} suffix="m" onChange={(v) => setInput("d_primary", v)} />
                  <NumberField label={t("distance_patient_secondary")} value={i.d_secondary} min={0.3} max={50} step={0.1} suffix="m" onChange={(v) => setInput("d_secondary", v)} />
                  <div className="sm:col-span-2">
                    <SelectField
                      label={t("geometry")}
                      value={i.geometry}
                      options={["leak_forward_back", "forward_back", "leak_side_scatter"].map((g) => ({ value: g, label: t(`geo_${g}`) }))}
                      onChange={(v) => setInput("geometry", v)}
                    />
                  </div>
                  <label className="flex items-center gap-2 text-sm sm:col-span-2">
                    <input type="checkbox" className="h-4 w-4 accent-teal" checked={i.include_primary} onChange={(e) => setInput("include_primary", e.target.checked)} />
                    {t("include_primary")}
                  </label>
                </div>
              )}

              {modality.builder === "ct" && (
                <div className="space-y-3">
                  {(i.exams as { exam: string; dlp: number; exams: number }[]).map((ex, idx) => (
                    <div key={idx} className="grid grid-cols-[1.2fr_1fr_1fr_auto] items-end gap-2">
                      <SelectField
                        label={t("examinations")}
                        value={ex.exam}
                        options={(modality.ct_exam_options as string[]).map((e) => ({ value: e, label: term(e) !== e ? term(e) : e.replace("_", " ") }))}
                        onChange={(v) => setInput("exams", i.exams.map((x: any, j: number) => (j === idx ? { ...x, exam: v, dlp: cat.ct_dlp_defaults[v] ?? x.dlp } : x)))}
                      />
                      <NumberField label={t("exam_dlp")} value={ex.dlp} min={1} onChange={(v) => setInput("exams", i.exams.map((x: any, j: number) => (j === idx ? { ...x, dlp: v } : x)))} />
                      <NumberField label={t("exam_count")} value={ex.exams} min={1} onChange={(v) => setInput("exams", i.exams.map((x: any, j: number) => (j === idx ? { ...x, exams: v } : x)))} />
                      <button
                        disabled={i.exams.length === 1}
                        onClick={() => setInput("exams", i.exams.filter((_: unknown, j: number) => j !== idx))}
                        className="mb-1 h-9 w-9 rounded-lg text-muted hover:bg-fail-bg hover:text-fail disabled:opacity-30"
                        aria-label={t("remove")}
                      >✕</button>
                    </div>
                  ))}
                  <button
                    onClick={() => {
                      const used = new Set(i.exams.map((x: any) => x.exam));
                      const next = (modality.ct_exam_options as string[]).find((e) => !used.has(e)) ?? "body_average";
                      setInput("exams", [...i.exams, { exam: next, dlp: cat.ct_dlp_defaults[next] ?? 550, exams: 50 }]);
                    }}
                    className="text-sm font-medium text-teal hover:underline"
                  >+ {t("add_exam")}</button>
                  <div className="grid gap-4 pt-1 sm:grid-cols-2">
                    <NumberField label={t("distance_scanner_barrier")} value={i.distance} min={0.3} max={50} step={0.1} suffix="m" onChange={(v) => setInput("distance", v)} />
                    <SelectField label={t("ct_kvp")} value={i.kvp} options={cat.ct_kvp_options.map((v) => ({ value: v, label: `\u2066${v} kVp\u2069` }))} onChange={(v) => setInput("kvp", v)} />
                  </div>
                </div>
              )}

              {modality.builder === "linac" && (
                <div className="grid gap-4 sm:grid-cols-2">
                  <div className="sm:col-span-2">
                    <Segmented
                      value={i.barrier_type}
                      options={[{ value: "primary", label: t("barrier_primary") }, { value: "secondary", label: t("barrier_secondary") }]}
                      onChange={(v) => setInput("barrier_type", v)}
                    />
                  </div>
                  <SelectField label={t("maximum_energy")} value={i.energy} options={cat.mv_options.map((v) => ({ value: v, label: `\u2066${v}\u2069` }))} onChange={(v) => setInput("energy", v)} />
                  <NumberField label={t("workload_isocentre")} value={i.workload} min={1} max={100000} step={10} onChange={(v) => setInput("workload", v)} />
                  <NumberField label={t("distance_isocentre_primary")} value={i.d_primary} min={0.3} max={50} step={0.1} suffix="m" onChange={(v) => setInput("d_primary", v)} />
                  <NumberField label={t("distance_isocentre_secondary")} value={i.d_secondary} min={0.3} max={50} step={0.1} suffix="m" onChange={(v) => setInput("d_secondary", v)} />
                  <NumberField label={t("use_factor")} value={i.use_factor} min={0} max={1} step={0.01} onChange={(v) => setInput("use_factor", v)} />
                  <NumberField label={t("imrt_factor")} value={i.imrt} min={1} max={10} step={0.1} onChange={(v) => setInput("imrt", v)} />
                  <SelectField label={t("scatter_angle")} value={i.scatter_angle} options={cat.scatter_angles.map((v) => ({ value: v, label: `${v}°` }))} onChange={(v) => setInput("scatter_angle", v)} />
                </div>
              )}

              {(modality.builder === "radionuclide" || modality.builder === "i131") && (
                <div className="grid gap-4 sm:grid-cols-3">
                  <NumberField
                    label={modality.builder === "i131" ? t("retained_activity") : t("activity_room", { nuclide: modality.nuclide ?? "" })}
                    value={i.activity} min={0.1} max={100000} suffix="mCi" onChange={(v) => setInput("activity", v)}
                  />
                  <NumberField label={modality.builder === "i131" ? t("distance_patient_barrier") : t("distance_source_barrier")} value={i.distance} min={0.3} max={50} step={0.1} suffix="m" onChange={(v) => setInput("distance", v)} />
                  <NumberField label={t("occupied_hours")} value={i.hours} min={1} max={168} suffix="h" onChange={(v) => setInput("hours", v)} />
                </div>
              )}
            </Section>

            <Section n="03" title={t("step_goal")}>
              <Segmented
                label={t("regulatory_framework")}
                value={design.framework}
                options={Object.entries(cat.frameworks).map(([k, v]) => ({ value: k, label: term(v) }))}
                onChange={(v) => set({ framework: v, custom_goal: null })}
              />
              <Segmented
                label={t("area_classification")}
                value={design.area_type}
                options={[
                  { value: "controlled", label: term("Controlled") },
                  { value: "uncontrolled", label: term("Uncontrolled / Public") },
                ]}
                onChange={(v) => set({ area_type: v, custom_goal: null })}
              />
              <div className="grid gap-4 sm:grid-cols-[1.6fr_1fr]">
                <SelectField
                  label={t("suggested_occupancy")}
                  value={design.occupancyIdx}
                  options={cat.occupancy.map((o, k) => {
                    const areas = term(o.areas);
                    return { value: k, label: `${o.fraction} · ${areas.length > 60 ? areas.slice(0, 58) + "…" : areas}` };
                  })}
                  onChange={(k) => set({ occupancyIdx: k, occupancy: cat.occupancy[k].T })}
                />
                <NumberField label={t("applied_occupancy")} value={design.occupancy} min={0.001} max={1} step={0.005} onChange={(v) => set({ occupancy: v })} />
              </div>
              <div className="flex flex-wrap items-center gap-3">
                <label className="flex items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    className="h-4 w-4 accent-teal"
                    checked={design.custom_goal !== null}
                    onChange={(e) => set({ custom_goal: e.target.checked ? result?.goal.P_weekly ?? 0.02 : null })}
                  />
                  {t("custom_goal_web")}
                </label>
                {design.custom_goal !== null && (
                  <div className="w-40">
                    <NumberField label="" value={design.custom_goal} min={0} max={100} step={0.001} onChange={(v) => set({ custom_goal: v })} />
                  </div>
                )}
                <span className="num ms-auto rounded-lg bg-mist px-3 py-1.5 text-xs text-navy-3">
                  P = {result && !result.error ? `${Number(result.goal.P_weekly.toPrecision(4))} ${unit}` : "…"}
                </span>
              </div>
            </Section>

            <Section n="04" title={t("step_barrier")}>
              <BarrierStack layers={design.layers} label={matLabel} />
              <div className="space-y-2">
                {design.layers.map((layer, idx) => (
                  <div key={layer.id} className="grid grid-cols-[auto_1.5fr_1fr_auto] items-center gap-2">
                    <span className="h-9 w-2.5 rounded-full border border-black/10" style={{ background: MATERIAL_COLORS[layer.material] }} />
                    <SelectField
                      label={idx === 0 ? `${t("layer")} · ${t("source_side")}` : `${t("layer")} ${idx + 1}`}
                      value={layer.material}
                      options={mats.some((m) => m.value === layer.material) ? mats : [{ value: layer.material, label: matLabel(layer.material) }, ...mats]}
                      onChange={(v) => set({ layers: design.layers.map((x) => (x.id === layer.id ? { ...x, material: v } : x)) })}
                    />
                    <NumberField
                      label={t("thickness_mm")}
                      value={layer.thickness}
                      min={0}
                      max={5000}
                      step={cat.increments[layer.material] ?? 1}
                      suffix="mm"
                      onChange={(v) => set({ layers: design.layers.map((x) => (x.id === layer.id ? { ...x, thickness: v } : x)) })}
                    />
                    <button
                      onClick={() => set({ layers: design.layers.filter((x) => x.id !== layer.id) })}
                      disabled={design.layers.length === 1}
                      className="mt-6 h-9 w-9 rounded-lg text-muted hover:bg-fail-bg hover:text-fail disabled:opacity-30"
                      aria-label={t("remove")}
                    >✕</button>
                  </div>
                ))}
              </div>
              <button
                onClick={() => set({ layers: [...design.layers, L(mats.find((m) => m.value === "lead")?.value ?? mats[0].value, 1)] })}
                className="text-sm font-medium text-teal hover:underline"
              >+ {t("add_layer")}</button>
              {result?.result?.merged && (
                <p className="rounded-xl bg-mist p-3 text-xs text-navy-3">{t("layers_merged", { detail: result.result.merged })}</p>
              )}
            </Section>
          </div>

          {/* RESULTS */}
          <div className="lg:sticky lg:top-24 lg:self-start">
            <div className={`space-y-4 transition-opacity ${busy ? "opacity-70" : ""}`}>
              {result?.error ? (
                <div className="rounded-2xl bg-fail-bg p-5 text-sm text-fail">
                  <strong>{t("barrier_not_evaluated")}</strong> — {result.error}
                </div>
              ) : result ? (
                <>
                  <Verdict a={result} />
                  {result.result.primary_missing && (
                    <p data-testid="primary-missing" className="rounded-2xl bg-review-bg p-4 text-sm leading-relaxed text-navy ring-1 ring-review/25">{t("primary_missing")}</p>
                  )}
                  {result.result.skipped.length > 0 && (
                    <p className="rounded-2xl bg-fail-bg p-4 text-sm text-fail">{t("rep_skipped", { list: result.result.skipped.map(matLabel).join(", ") })}</p>
                  )}
                  <Metrics a={result} />
                  <DepthChart a={result} layers={design.layers} />
                  <Options a={result} label={matLabel} onUse={(o) => set({ layers: [L(o.material, o.preferred_mm)] })} />
                  <Components a={result} />
                  <Notes a={result} />
                </>
              ) : (
                <div className="h-64 animate-pulse rounded-2xl bg-white" />
              )}
              <p className="px-1 text-xs leading-relaxed text-muted">{t("disclaimer")}</p>
            </div>
          </div>
        </div>
      </div>
      {report && (
        <CalcReport snap={report} cat={cat} modality={cat.modalities.find((m) => m.key === report.design.modality)!} matLabel={matLabel} onClose={() => setReport(undefined)} />
      )}
    </div>
  );
}

function BarrierStack({ layers, label }: { layers: Layer[]; label: (k: string) => string }) {
  const { t } = useLang();
  const total = layers.reduce((s, l) => s + Math.max(0, l.thickness), 0) || 1;
  return (
    <div>
      <div className="flex justify-between text-[11px] text-muted">
        <span>☢ {t("source_side")}</span>
        <span>{t("occupied_side")} 👤</span>
      </div>
      <div className="mt-1.5 flex h-10 overflow-hidden rounded-xl border border-line">
        {layers.filter((l) => l.thickness > 0).map((l) => (
          <div
            key={l.id}
            title={`${l.thickness} mm ${label(l.material)}`}
            className={`flex min-w-[6px] items-center justify-center overflow-hidden text-[10px] font-medium ${["lead", "steel"].includes(l.material) ? "text-white" : "text-navy"}`}
            style={{ flexGrow: Math.max(l.thickness / total, 0.04), flexBasis: 0, background: MATERIAL_COLORS[l.material] }}
          >
            <span className="num truncate px-1">{l.thickness}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
