"use client";

import dynamic from "next/dynamic";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useLang } from "@/lib/i18n";
import { call, useEngineStatus } from "@/lib/engine";
import { EngineSplash } from "@/components/EngineSplash";
import { NumberField, Section, Segmented, SelectField } from "@/components/calc/fields";
import { Num } from "@/components/calc/results";
import { ReportButton } from "@/components/report/Report";
import { RoomReport, type RoomSnapshot } from "@/components/report/RoomReport";
import { MATERIAL_COLORS } from "@/components/calc/types";
import { PlanEditor, type Selection } from "@/components/room/PlanEditor";
import { computeField, LEGEND_GRADIENT, LOG_MAX, LOG_MIN, simGrid, type SimResult } from "@/components/room/field";
import {
  PRESETS, STATUS_COLOR, WALL_IDS, clone, localisePreset, decodeRoom, encodeRoom, fitToRoom, wallSpan,
  type Mode, type Opening, type PathResult, type RoomAssessment, type RoomCatalog, type RoomDesign, type Wall, type WallId,
} from "@/components/room/types";

const RoomScene = dynamic(() => import("@/components/room/RoomScene"), {
  ssr: false,
  loading: () => <div className="h-full w-full animate-pulse bg-ink" />,
});

type Evaluated = { design: RoomDesign; mode: Mode; result: RoomAssessment };

export default function RoomPage() {
  const { t, term, lang } = useLang();
  const engine = useEngineStatus();
  const [cat, setCat] = useState<RoomCatalog>();
  const [design, setDesign] = useState<RoomDesign>();
  const [mode, setMode] = useState<Mode>("check");
  const [preset, setPreset] = useState("pet");
  const [view, setView] = useState<"plan" | "3d">("plan");
  const [mapSrc, setMapSrc] = useState<"off" | "analytic" | "sim">("analytic");
  const [sim, setSim] = useState<{ key: string; r: SimResult }>();
  const [simStage, setSimStage] = useState<string | null>(null);
  const [simErr, setSimErr] = useState<string>();
  const simBusy = useRef(false);
  const simLoaded = useRef(false);
  const [sel, setSel] = useState<Selection>({ wall: "N", opening: null });
  const [evaluated, setEvaluated] = useState<Evaluated>();
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState(false);
  const [report, setReport] = useState<RoomSnapshot>();
  const runId = useRef(0);

  useEffect(() => {
    if (engine.status !== "ready") return;
    call<RoomCatalog>("room_catalog").then((c) => {
      setCat(c);
      const h = window.location.hash;
      const fromHash = h.startsWith("#r=") ? decodeRoom(h.slice(3)) : null;
      if (fromHash) {
        setDesign(fromHash.d);
        setMode(fromHash.m);
        setPreset("");
      } else {
        setDesign(localisePreset(clone(PRESETS[0].design), lang));
      }
    });
  }, [engine.status]);

  useEffect(() => {
    if (!design) return;
    const id = ++runId.current;
    setBusy(true);
    const snapshot = design;
    const timer = window.setTimeout(() => {
      call<RoomAssessment>("room_assess", { design: snapshot, mode }).then((r) => {
        if (id !== runId.current) return;
        setEvaluated({ design: snapshot, mode, result: r });
        setBusy(false);
      });
      window.history.replaceState(null, "", `#r=${encodeRoom(snapshot, mode)}`);
    }, 120);
    return () => window.clearTimeout(timer);
  }, [design, mode]);

  const result = evaluated?.result;
  const ok = result && !result.error && !result.errors;
  const field = useMemo(
    () => (evaluated && ok ? computeField(evaluated.design, evaluated.result) : undefined),
    [evaluated, ok],
  );

  const simKey = evaluated && ok ? JSON.stringify(evaluated.design) : "";
  const latest = useRef<Evaluated | undefined>(undefined);
  latest.current = evaluated && ok ? evaluated : undefined;

  const runSim = useCallback(() => {
    const ev = latest.current;
    if (!ev || simBusy.current) return;
    simBusy.current = true;
    const key = JSON.stringify(ev.design);
    setSimErr(undefined);
    setSimStage(t("room_sim_stage_start"));
    call<SimResult>("field_run", { design: ev.design, unshielded_1m: ev.result.unshielded_1m }, (p) => {
      const q = p as { stage: string; done?: number };
      setSimStage(q.stage === "pass" ? t("room_sim_stage_pass").replace("{n}", String((q.done ?? 0) + 1)) : t(`room_sim_stage_${q.stage}`));
    })
      .then((r) => {
        if (r.error) throw new Error(r.error);
        simLoaded.current = true;
        setSim({ key, r });
      })
      .catch((e) => setSimErr(String(e?.message ?? e)))
      .finally(() => {
        simBusy.current = false;
        setSimStage(null);
      });
  }, [t]);

  // Once the network is loaded, keep the simulated map in step with the design.
  useEffect(() => {
    if (mapSrc !== "sim" || !simLoaded.current || !simKey || sim?.key === simKey || simStage || simErr) return;
    const timer = window.setTimeout(runSim, 600);
    return () => window.clearTimeout(timer);
  }, [mapSrc, simKey, sim?.key, simStage, simErr, runSim]);

  const simField = useMemo(() => (sim ? simGrid(sim.r) : undefined), [sim]);
  const showField = mapSrc !== "off";
  const shownField = mapSrc === "sim" ? simField : mapSrc === "analytic" ? field : undefined;

  const update = useCallback((d: RoomDesign) => setDesign(d), []);
  const setWall = useCallback(
    (id: WallId, patch: Partial<Wall>) =>
      setDesign((d) => (d ? { ...d, walls: d.walls.map((w) => (w.id === id ? { ...w, ...patch } : w)) } : d)),
    [],
  );
  const matLabel = useCallback(
    (k: string) => {
      const name = cat?.materials[k]?.name ?? k;
      return lang === "ar" ? (term(name) !== name ? term(name) : term(k)) : name;
    },
    [cat, lang, term],
  );

  if (engine.status !== "ready" || !cat || !design) {
    return <EngineSplash error={engine.status === "error" ? engine.error : undefined} />;
  }

  const wall = design.walls.find((w) => w.id === sel.wall)!;
  const mats = (cat.wall_materials[design.source.isotope] ?? []).map((m) => ({ value: m, label: matLabel(m) }));
  const pathLabel = (p: PathResult) => {
    const w = t(`room_wall_${p.wall}`);
    return p.kind === "wall" ? w : `${w} · ${t(`room_kind_${p.kind}`)}`;
  };
  const statusOf = (id: WallId) => result?.paths?.find((p) => p.wall === id && p.kind === "wall")?.status;
  const unit = lang === "ar" ? "mSv/أسبوع" : "mSv/wk";

  const loadPreset = (key: string) => {
    const p = PRESETS.find((x) => x.key === key);
    if (!p) return;
    setPreset(key);
    setDesign(localisePreset(clone(p.design), lang));
    setSel({ wall: "N", opening: null });
  };

  return (
    <div className="bg-mist/60">
      <div className="mx-auto max-w-7xl px-5 py-8 lg:py-10">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <div className="kicker">{t("room_kicker")}</div>
            <h1 className="mt-2 text-3xl font-semibold tracking-tight">{t("room_page_title")}</h1>
            <p className="mt-1 max-w-2xl text-muted">{t("room_page_sub")}</p>
          </div>
          <div className="flex flex-wrap items-end gap-2">
            <div className="w-56">
              <SelectField
                label={t("room_preset")}
                value={preset}
                options={[...(preset ? [] : [{ value: "", label: t("room_preset_custom") }]), ...PRESETS.map((p) => ({ value: p.key, label: t(`room_preset_${p.key}`) }))]}
                onChange={loadPreset}
              />
            </div>
            <button
              onClick={() => {
                navigator.clipboard?.writeText(window.location.href);
                setCopied(true);
                window.setTimeout(() => setCopied(false), 1800);
              }}
              className="h-[42px] rounded-full bg-navy px-4 text-sm font-medium text-white hover:bg-navy-2"
            >
              {copied ? `✓ ${t("copied")}` : t("share")}
            </button>
            <ReportButton
              disabled={busy || !!simStage || !ok || !field}
              onClick={() => evaluated && field && setReport({
                ...evaluated, link: window.location.href, field,
                // The simulated map belongs in the report only if it was run on this exact design.
                sim: sim && simField && sim.key === simKey ? { r: sim.r, grid: simField } : undefined,
              })}
            />
          </div>
        </div>

        <div className="mt-6 grid grid-cols-[minmax(0,1fr)] gap-6 lg:grid-cols-[minmax(0,1.45fr)_minmax(0,1fr)]">
          {/* CANVAS + RESULTS */}
          <div className="space-y-5">
            <div className="overflow-hidden rounded-2xl border border-line bg-white shadow-[0_1px_2px_rgba(16,42,67,0.04)]">
              <div className="flex flex-wrap items-center gap-3 border-b border-line px-4 py-3">
                <div className="w-48">
                  <Segmented value={view} options={[{ value: "plan", label: t("room_view_plan") }, { value: "3d", label: t("room_view_3d") }]} onChange={setView} />
                </div>
                <div className="flex w-full items-center gap-2 text-sm sm:w-auto">
                  <span className="shrink-0 text-muted">{t("room_dose_map")}</span>
                  <div className="min-w-0 flex-1 whitespace-nowrap sm:w-[21rem] sm:flex-none" data-testid="map-source">
                    <Segmented
                      value={mapSrc}
                      options={[
                        { value: "off", label: t("room_map_off") },
                        { value: "analytic", label: t("room_map_analytic") },
                        { value: "sim", label: t("room_map_sim") },
                      ]}
                      onChange={setMapSrc}
                    />
                  </div>
                </div>
                <span className={`ms-auto text-xs text-muted transition-opacity ${busy || simStage ? "opacity-100" : "opacity-0"}`}>
                  {simStage ?? t("room_updating")}
                </span>
              </div>
              <div className={`relative ${view === "3d" ? "h-[440px] sm:h-[520px]" : ""}`} data-testid="room-canvas">
                {mapSrc === "sim" && !sim && (
                  <SimCard stage={simStage} error={simErr} onRun={runSim} />
                )}
                {view === "plan" ? (
                  <PlanEditor
                    design={design}
                    onChange={(d) => { setPreset(""); update(d); }}
                    assessment={ok && evaluated?.design === design ? result : ok ? result : undefined}
                    field={shownField}
                    showField={showField && !!shownField}
                    selected={sel}
                    onSelect={setSel}
                  />
                ) : (
                  <RoomScene
                    design={evaluated && ok ? evaluated.design : design}
                    assessment={ok ? result : undefined}
                    field={shownField}
                    labels={{ wall: (id) => t(`room_wall_${id}`), status: (s) => t(`legend_${s}`), source: t("room_source") }}
                  />
                )}
              </div>
              {showField && shownField && (
                <div className="flex flex-wrap items-center gap-3 border-t border-line px-4 py-3 text-[11px] text-muted">
                  <span className="font-medium text-navy-3">{t("room_dose_legend")}</span>
                  <div className="min-w-[180px] flex-1" dir="ltr">
                    <div className="h-2.5 rounded-full" style={{ background: LEGEND_GRADIENT }} />
                    <div className="num mt-1 flex justify-between">
                      {Array.from({ length: LOG_MAX - LOG_MIN + 1 }, (_, k) => LOG_MIN + k).map((e) => (
                        <span key={e}>{e === 0 ? "1" : <>10<sup>{e}</sup></>}</span>
                      ))}
                    </div>
                  </div>
                  <span className="num">{unit}</span>
                </div>
              )}
              {mapSrc === "sim" && sim && (
                <SimInfo r={sim.r} unit={unit} stale={sim.key !== simKey} error={simErr} matLabel={matLabel} onRun={runSim} running={!!simStage} />
              )}
            </div>

            {result?.errors ? (
              <div className="rounded-2xl bg-review-bg p-5 text-sm text-navy">
                <strong>{t("room_invalid")}</strong>
                <ul className="mt-2 list-disc ps-5">{result.errors.map((e) => <li key={e}>{e}</li>)}</ul>
              </div>
            ) : result?.error ? (
              <div className="rounded-2xl bg-fail-bg p-5 text-sm text-fail"><strong>{t("barrier_not_evaluated")}</strong> — {result.error}</div>
            ) : result ? (
              <div className={`space-y-5 transition-opacity ${busy ? "opacity-70" : ""}`}>
                <RoomVerdict r={result} label={pathLabel} />
                <PathTable r={result} mode={mode} label={pathLabel} unit={unit} matLabel={matLabel}
                  onPick={(p) => setSel({ wall: p.wall, opening: p.kind === "wall" ? null : result.paths.filter((x) => x.wall === p.wall && x.kind !== "wall").indexOf(p) })} />
                <Costs r={result} />
                <p className="px-1 text-xs leading-relaxed text-muted">{t("room_field_note")} {t("disclaimer")}</p>
              </div>
            ) : (
              <div className="h-40 animate-pulse rounded-2xl bg-white" />
            )}
          </div>

          {/* INSPECTOR */}
          <div className="space-y-5">
            <Section n="01" title={t("room_mode")}>
              <Segmented
                value={mode}
                options={[{ value: "check", label: t("existing_check") }, { value: "design", label: t("shielding_design") }]}
                onChange={setMode}
              />
              <p className="text-xs leading-relaxed text-muted">{t(mode === "check" ? "room_mode_check_help" : "room_mode_design_help")}</p>
              <Segmented
                label={t("regulatory_framework")}
                value={design.framework}
                options={Object.entries(cat.frameworks).map(([k, v]) => ({ value: k, label: term(v) }))}
                onChange={(v) => update({ ...design, framework: v })}
              />
            </Section>

            <Section n="02" title={t("room_source")}>
              <div className="grid grid-cols-3 gap-3">
                <NumberField label={t("room_width_s")} value={design.room.width_m} min={1.5} max={20} step={0.1} suffix="m"
                  onChange={(v) => { setPreset(""); update(fitToRoom({ ...design, room: { ...design.room, width_m: v } })); }} />
                <NumberField label={t("room_length_s")} value={design.room.length_m} min={1.5} max={20} step={0.1} suffix="m"
                  onChange={(v) => { setPreset(""); update(fitToRoom({ ...design, room: { ...design.room, length_m: v } })); }} />
                <NumberField label={t("room_height")} value={design.room.height_m} min={2} max={10} step={0.1} suffix="m"
                  onChange={(v) => update({ ...design, room: { ...design.room, height_m: v } })} />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <SelectField
                  label={t("room_isotope")}
                  value={design.source.isotope}
                  options={cat.isotopes.map((i) => ({ value: i, label: i }))}
                  onChange={(v) => {
                    setPreset("");
                    const ok = cat.wall_materials[v] ?? [];
                    update({
                      ...design,
                      source: { ...design.source, isotope: v },
                      walls: design.walls.map((w) => (ok.includes(w.material1) ? w : { ...w, material1: ok[0] ?? "concrete" })),
                    });
                  }}
                />
                <NumberField label={t("activity_patient")} value={design.source.activity_MBq} min={1} max={100000} suffix="MBq"
                  onChange={(v) => { setPreset(""); update({ ...design, source: { ...design.source, activity_MBq: v } }); }} />
                <NumberField label={t("patients_per_week")} value={design.source.patients_per_week} min={0.1} max={10000}
                  onChange={(v) => { setPreset(""); update({ ...design, source: { ...design.source, patients_per_week: v } }); }} />
                <NumberField label={t("residence_patient")} value={design.source.residence_min} min={1} max={10080} suffix="min"
                  onChange={(v) => { setPreset(""); update({ ...design, source: { ...design.source, residence_min: v } }); }} />
                <NumberField label={t("source_x")} value={design.source.x_m} min={0.05} max={design.room.width_m - 0.05} step={0.05} suffix="m"
                  onChange={(v) => update({ ...design, source: { ...design.source, x_m: v } })} />
                <NumberField label={t("source_y")} value={design.source.y_m} min={0.05} max={design.room.length_m - 0.05} step={0.05} suffix="m"
                  onChange={(v) => update({ ...design, source: { ...design.source, y_m: v } })} />
              </div>
            </Section>

            <Section n="03" title={t("room_walls")}>
              <div className="grid grid-cols-4 gap-1 rounded-xl bg-mist p-1">
                {WALL_IDS.map((id) => {
                  const st = statusOf(id);
                  return (
                    <button key={id} onClick={() => setSel({ wall: id, opening: null })}
                      className={`flex items-center justify-center gap-1.5 rounded-lg px-2 py-2 text-sm transition ${sel.wall === id ? "bg-white font-medium text-navy shadow-sm" : "text-muted hover:text-navy"}`}>
                      <span className="h-2 w-2 rounded-full" style={{ background: st ? STATUS_COLOR[st] : "#bcccdc" }} />
                      {t(`room_wall_${id}`)}
                    </button>
                  );
                })}
              </div>
              <WallEditor
                key={wall.id}
                wall={wall}
                span={wallSpan(design, wall.id)}
                mats={mats}
                occupancy={cat.occupancy}
                mode={mode}
                suggestion={result?.paths?.find((p) => p.wall === wall.id && p.kind === "wall")?.suggested_mm ?? null}
                selectedOpening={sel.opening}
                onSelectOpening={(i) => setSel({ wall: wall.id, opening: i })}
                matLabel={matLabel}
                onChange={(patch) => { setPreset(""); setWall(wall.id, patch); }}
              />
            </Section>
          </div>
        </div>
      </div>
      {report && <RoomReport snap={report} cat={cat} matLabel={matLabel} unit={unit} onClose={() => setReport(undefined)} />}
    </div>
  );
}

function RoomVerdict({ r, label }: { r: RoomAssessment; label: (p: PathResult) => string }) {
  const { t } = useLang();
  const tone = { PASS: "bg-pass-bg text-teal ring-teal/20", REVIEW: "bg-review-bg text-review ring-review/25", FAIL: "bg-fail-bg text-fail ring-fail/25" }[r.status];
  const crit = r.paths.find((p) => p.label === r.critical);
  return (
    <div data-testid="room-verdict" data-status={r.status} className={`rounded-2xl p-5 ring-1 ${tone}`}>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="text-xl font-bold tracking-wide">{t(`status_${r.status}`)}</div>
          <p className="mt-1 max-w-xl text-sm text-navy-3">{t(`room_status_${r.status}`)}</p>
        </div>
        <div className="grid grid-cols-3 gap-4 text-navy">
          <div>
            <div className="text-[11px] text-muted">{t("room_paths_evaluated")}</div>
            <div className="num mt-0.5 text-lg font-semibold">{r.counts.evaluated}</div>
          </div>
          <div>
            <div className="text-[11px] text-muted">{t("room_paths_failed")}</div>
            <div className="num mt-0.5 text-lg font-semibold">{r.counts.failed}</div>
          </div>
          <div>
            <div className="text-[11px] text-muted">{t("room_paths_unknown")}</div>
            <div className="num mt-0.5 text-lg font-semibold">{r.counts.unknown}</div>
          </div>
        </div>
      </div>
      {crit && (
        <p className="mt-3 text-sm text-navy-3">
          {t("room_critical")}: <strong className="text-navy">{label(crit)}</strong>
          {crit.margin !== null && <> · {t("margin")} ×<Num v={crit.margin} /></>}
        </p>
      )}
    </div>
  );
}

function PathTable({ r, mode, label, unit, matLabel, onPick }: {
  r: RoomAssessment; mode: Mode; label: (p: PathResult) => string; unit: string; matLabel: (k: string) => string; onPick: (p: PathResult) => void;
}) {
  const { t } = useLang();
  return (
    <div className="overflow-hidden rounded-2xl border border-line bg-white">
      <div className="overflow-x-auto">
        <table className="w-full min-w-[560px] text-sm">
          <thead className="bg-mist text-xs text-muted">
            <tr>
              <th className="px-4 py-2.5 text-start font-medium">{t("room_col_path")}</th>
              <th className="px-3 py-2.5 text-start font-medium">{t("column_status")}</th>
              <th className="px-3 py-2.5 text-end font-medium">{t("room_col_dose")} <span className="num">({unit})</span></th>
              <th className="px-3 py-2.5 text-end font-medium">{t("design_limit_pt")}</th>
              <th className="px-3 py-2.5 text-end font-medium">{t("margin")}</th>
              {mode === "design" && <th className="px-4 py-2.5 text-end font-medium">{t("room_col_suggested")}</th>}
            </tr>
          </thead>
          <tbody>
            {r.paths.map((p, i) => (
              <tr key={i} onClick={() => onPick(p)} className="cursor-pointer border-t border-line hover:bg-mist/60" title={p.note}>
                <td className="px-4 py-2.5 font-medium">{label(p)}</td>
                <td className="px-3 py-2.5">
                  <span className="inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-xs font-semibold text-white" style={{ background: STATUS_COLOR[p.status] }}>
                    {t(p.dose === null ? "room_not_evaluated" : `legend_${p.status}`)}
                  </span>
                </td>
                <td className="px-3 py-2.5 text-end">{p.dose === null ? "—" : <Num v={p.dose} />}</td>
                <td className="px-3 py-2.5 text-end">{p.goal_over_T === null ? "—" : <Num v={p.goal_over_T} />}</td>
                <td className="px-3 py-2.5 text-end">{p.margin === null ? "—" : <>×<Num v={p.margin} /></>}</td>
                {mode === "design" && (
                  <td className="px-4 py-2.5 text-end">
                    {p.suggested_mm !== null ? <><Num v={p.suggested_mm} /> <span className="text-xs text-muted">mm {p.material ? matLabel(p.material) : ""}</span></> : "—"}
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {r.paths.some((p) => p.kind === "duct") && <p className="border-t border-line px-4 py-2.5 text-xs text-muted">{t("room_duct_note")}</p>}
    </div>
  );
}

function Costs({ r }: { r: RoomAssessment }) {
  const { t } = useLang();
  const c = r.costs;
  if (!c || c.error || !c.priced) return null;
  const usd = (v: number) => `$${Math.round(v).toLocaleString("en-US")}`;
  return (
    <div className="grid gap-3 sm:grid-cols-3">
      <div className="rounded-xl border border-line bg-white p-4">
        <div className="text-[11px] text-muted">{t("room_cost_total")}</div>
        <div className="num mt-1 text-lg font-semibold">{usd(c.total_usd)}</div>
      </div>
      <div className="rounded-xl border border-line bg-white p-4">
        <div className="text-[11px] text-muted">{t("room_cost_cheapest")}</div>
        <div className="num mt-1 text-lg font-semibold">{usd(c.cheapest_usd)}</div>
      </div>
      <div className="rounded-xl border border-line bg-white p-4">
        <div className="text-[11px] text-muted">{t("room_cost_weight")}</div>
        <div className="num mt-1 text-lg font-semibold">{Math.round(c.weight_kg).toLocaleString("en-US")} kg</div>
      </div>
      <p className="text-xs text-muted sm:col-span-3">{t("room_cost_note", { n: c.priced, total: c.walls })}</p>
    </div>
  );
}

function WallEditor({
  wall, span, mats, occupancy, mode, suggestion, selectedOpening, onSelectOpening, matLabel, onChange,
}: {
  wall: Wall; span: number; mats: { value: string; label: string }[]; occupancy: { label: string; T: number }[];
  mode: Mode; suggestion: number | null; selectedOpening: number | null; onSelectOpening: (i: number) => void;
  matLabel: (k: string) => string; onChange: (patch: Partial<Wall>) => void;
}) {
  const { t } = useLang();
  const layers: { m: string | null; t: number; mk: "material1" | "material2" | "material3"; tk: "thickness1_mm" | "thickness2_mm" | "thickness3_mm" }[] = [
    { m: wall.material1, t: wall.thickness1_mm, mk: "material1", tk: "thickness1_mm" },
  ];
  if (wall.material2) layers.push({ m: wall.material2, t: wall.thickness2_mm, mk: "material2", tk: "thickness2_mm" });
  if (wall.material2 && wall.material3) layers.push({ m: wall.material3, t: wall.thickness3_mm, mk: "material3", tk: "thickness3_mm" });
  const occIdx = occupancy.findIndex((o) => Math.abs(o.T - wall.adjacent.occupancy_T) < 1e-9);
  const setAdj = (p: Partial<Wall["adjacent"]>) => onChange({ adjacent: { ...wall.adjacent, ...p } });
  const setOp = (i: number, p: Partial<Opening>) =>
    onChange({
      openings: wall.openings.map((o, k) => {
        if (k !== i) return o;
        const n = { ...o, ...p };
        n.width_m = Math.min(n.width_m, span);
        const half = n.width_m / 2;
        n.center_along_wall_m = Math.min(span - half, Math.max(half, n.center_along_wall_m));
        return n;
      }),
    });
  const addOpening = (kind: "door" | "window") =>
    onChange({ openings: [...wall.openings, { kind, center_along_wall_m: span / 2, width_m: Math.min(1, span), lead_equiv_mm: 2, radius_mm: 0 }] });

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-[1.4fr_1fr] gap-3">
        <label className="block">
          <span className="label">{t("adjacent_area")}</span>
          <input className="field" value={wall.adjacent.name} placeholder={t("adjacent_placeholder")} onChange={(e) => setAdj({ name: e.target.value })} />
        </label>
        <div>
          <Segmented
            label={t("room_area_kind")}
            value={wall.adjacent.kind}
            options={[{ value: "controlled", label: t("room_controlled") }, { value: "public", label: t("room_public") }]}
            onChange={(v) => setAdj({ kind: v })}
          />
        </div>
      </div>
      <div className="grid grid-cols-[1.6fr_1fr] gap-3">
        <SelectField
          label={t("suggested_occupancy")}
          value={occIdx}
          options={[...(occIdx < 0 ? [{ value: -1, label: t("room_occ_custom") }] : []), ...occupancy.map((o, k) => ({ value: k, label: t(`room_occ_${k}`) }))]}
          onChange={(k) => k >= 0 && setAdj({ occupancy_T: occupancy[k].T })}
        />
        <NumberField label={t("occupancy_t")} value={wall.adjacent.occupancy_T} min={0.001} max={1} step={0.005} onChange={(v) => setAdj({ occupancy_T: v })} />
      </div>

      <div>
        <span className="label">{t("room_buildup")}</span>
        <div className="space-y-2">
          {layers.map((l, idx) => (
            <div key={l.mk} className="grid grid-cols-[auto_1.5fr_1fr_auto] items-end gap-2">
              <span className="mb-1 h-9 w-2.5 rounded-full border border-black/10" style={{ background: MATERIAL_COLORS[l.m ?? ""] ?? "#fff" }} />
              <SelectField
                label={idx === 0 ? `${t("layer")} · ${t("source_side")}` : `${t("layer")} ${idx + 1}`}
                value={l.m ?? ""}
                options={mats.some((m) => m.value === l.m) ? mats : [{ value: l.m ?? "", label: matLabel(l.m ?? "") }, ...mats]}
                onChange={(v) => onChange({ [l.mk]: v } as Partial<Wall>)}
              />
              <NumberField label={t("thickness_mm")} value={l.t} min={0} max={3000} suffix="mm" onChange={(v) => onChange({ [l.tk]: v } as Partial<Wall>)} />
              <button
                disabled={idx === 0}
                onClick={() =>
                  onChange(
                    idx === 1
                      ? { material2: wall.material3, thickness2_mm: wall.thickness3_mm, material3: null, thickness3_mm: 0 }
                      : { material3: null, thickness3_mm: 0 },
                  )
                }
                className="mb-0.5 h-9 w-9 rounded-lg text-muted hover:bg-fail-bg hover:text-fail disabled:opacity-0"
                aria-label={t("remove")}
              >✕</button>
            </div>
          ))}
        </div>
        {layers.length < 3 && (
          <button
            onClick={() =>
              onChange(layers.length === 1 ? { material2: mats.find((m) => m.value === "lead")?.value ?? mats[0]?.value, thickness2_mm: 2 } : { material3: mats[0]?.value, thickness3_mm: 50 })
            }
            className="mt-2 text-sm font-medium text-teal hover:underline"
          >+ {t("add_layer")}</button>
        )}
        {mode === "design" && (
          <p className="mt-3 rounded-xl bg-pass-bg p-3 text-xs leading-relaxed text-navy-3">
            {suggestion !== null
              ? t("room_suggestion", { mm: suggestion, material: matLabel(wall.material1) })
              : t("room_mode_design_help")}
          </p>
        )}
      </div>

      <div>
        <span className="label">{t("openings_penetrations")}</span>
        {wall.openings.length === 0 && <p className="text-xs text-muted">{t("no_openings")}</p>}
        <div className="space-y-2">
          {wall.openings.map((o, i) => (
            <div key={i} onClick={() => onSelectOpening(i)}
              className={`rounded-xl border p-3 ${selectedOpening === i ? "border-teal bg-pass-bg/40" : "border-line"}`}>
              <div className="mb-2 flex items-center justify-between">
                <span className="text-sm font-medium">{t(`room_kind_${o.kind}`)} {i + 1}</span>
                <button
                  onClick={(e) => { e.stopPropagation(); onChange({ openings: wall.openings.filter((_, k) => k !== i) }); }}
                  className="h-7 w-7 rounded-lg text-muted hover:bg-fail-bg hover:text-fail"
                  aria-label={t("remove_opening")}
                >✕</button>
              </div>
              <div className="grid grid-cols-2 gap-2 xl:grid-cols-4">
              <SelectField
                label={t("opening_type")}
                value={o.kind}
                options={[
                  { value: "door", label: t("room_kind_door") },
                  { value: "window", label: t("room_kind_window") },
                  ...(o.kind === "duct" ? [{ value: "duct" as const, label: t("room_kind_duct") }] : []),
                ]}
                onChange={(v) => setOp(i, { kind: v })}
              />
              <NumberField label={t("room_op_pos")} value={o.center_along_wall_m} min={0} max={span} step={0.05} suffix="m" onChange={(v) => setOp(i, { center_along_wall_m: v })} />
              <NumberField label={t("room_op_width")} value={o.width_m} min={0.2} max={span} step={0.05} suffix="m" onChange={(v) => setOp(i, { width_m: v })} />
              {o.kind === "duct" ? (
                <NumberField label={t("room_op_radius")} value={o.radius_mm} min={0} max={500} suffix="mm" onChange={(v) => setOp(i, { radius_mm: v })} />
              ) : (
                <NumberField label={t("room_op_pb")} value={o.lead_equiv_mm} min={0} max={50} step={0.5} suffix="mm Pb" onChange={(v) => setOp(i, { lead_equiv_mm: v })} />
              )}
              </div>
            </div>
          ))}
        </div>
        <div className="mt-2 flex gap-4">
          <button onClick={() => addOpening("door")} className="text-sm font-medium text-teal hover:underline">+ {t("room_add_door")}</button>
          <button onClick={() => addOpening("window")} className="text-sm font-medium text-teal hover:underline">+ {t("room_add_window")}</button>
        </div>
      </div>
    </div>
  );
}

function SimCard({ stage, error, onRun }: { stage: string | null; error?: string; onRun: () => void }) {
  const { t } = useLang();
  return (
    <div className="absolute inset-0 z-10 flex items-center justify-center bg-white/80 p-5 backdrop-blur-sm" data-testid="sim-card">
      <div className="max-w-md rounded-2xl border border-line bg-white p-6 text-center shadow-[0_8px_30px_rgba(16,42,67,0.12)]">
        <span className="rounded-full bg-teal/10 px-2.5 py-0.5 text-[11px] font-semibold uppercase tracking-wide text-teal">{t("room_sim_badge")}</span>
        <h3 className="mt-3 text-lg font-semibold text-navy">{t("room_sim_title")}</h3>
        <p className="mt-2 text-sm leading-relaxed text-muted">{t("room_sim_body")}</p>
        {error && <p className="mt-3 rounded-lg bg-fail-bg px-3 py-2 text-xs text-fail">{t("room_sim_error")}: {error}</p>}
        <button
          onClick={onRun}
          disabled={!!stage}
          className="mt-5 inline-flex h-11 items-center gap-2 rounded-full bg-teal px-6 text-sm font-semibold text-white hover:bg-teal/90 disabled:opacity-70"
          data-testid="sim-run"
        >
          {stage ? <><span className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white/40 border-t-white" />{stage}</> : t("room_sim_run")}
        </button>
      </div>
    </div>
  );
}

function SimInfo({ r, unit, stale, error, matLabel, onRun, running }: {
  r: SimResult; unit: string; stale: boolean; error?: string; matLabel: (k: string) => string; onRun: () => void; running: boolean;
}) {
  const { t } = useLang();
  return (
    <div className="space-y-2 border-t border-line bg-mist/50 px-4 py-3 text-xs text-muted" data-testid="sim-info">
      <div className="flex flex-wrap items-center gap-x-5 gap-y-1">
        <span className="rounded-full bg-teal/10 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-teal">{t("room_sim_badge")}</span>
        {r.shell_p95 != null && (
          <span>{t("room_sim_p95")}: <strong className="num text-navy" data-testid="sim-p95"><Num v={r.shell_p95} /> {unit}</strong></span>
        )}
        <span>{t("room_sim_box")} <strong className="text-navy">{matLabel(r.material)}</strong></span>
        {(stale || error) && !running && (
          <button onClick={onRun} className="ms-auto rounded-full border border-line bg-white px-3 py-1 font-medium text-navy hover:border-teal">{t("room_sim_rerun")}</button>
        )}
      </div>
      {error && <p className="text-fail">{t("room_sim_error")}: {error}</p>}
      <p className="leading-relaxed">{t("room_sim_note").replace("{material}", matLabel(r.material))}</p>
      {r.warnings.length > 0 && (
        <ul className="list-disc ps-5" dir="ltr">{r.warnings.map((w) => <li key={w}>{w}</li>)}</ul>
      )}
    </div>
  );
}
