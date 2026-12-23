"use client";

import type { ReactNode } from "react";
import { useLang } from "@/lib/i18n";
import { DepthChart, Num } from "@/components/calc/results";
import type { Assessment, Catalog, Design, Modality } from "@/components/calc/types";
import { Block, EnglishList, Pairs, Report, ReportVerdict, Table } from "./Report";

const Q = ({ v, u }: { v: ReactNode; u?: string }) => <span className="num">{v}{u ? ` ${u}` : ""}</span>;

export type CalcSnapshot = { design: Design; result: Assessment; link: string };

export function CalcReport({ snap, cat, modality, matLabel, onClose }: {
  snap: CalcSnapshot; cat: Catalog; modality: Modality; matLabel: (k: string) => string; onClose: () => void;
}) {
  const { t, term } = useLang();
  const { design, result: a, link } = snap;
  const r = a.result;
  const i = design.inputs;
  const exam = (e: string) => (term(e) !== e ? term(e) : e.replace("_", " "));

  const inputs: [string, ReactNode][] = (() => {
    switch (modality.builder) {
      case "diagnostic":
        return [
          [t("maximum_tube_potential"), <Q key="" v={i.kvp} u="kVp" />],
          [t("patients_week"), <Q key="" v={i.patients} />],
          [t("distance_source_primary"), i.include_primary === false || r.primary_missing ? "—" : <Q key="" v={i.d_primary} u="m" />],
          [t("distance_patient_secondary"), <Q key="" v={i.d_secondary} u="m" />],
          [t("geometry"), t(`geo_${i.geometry}`)],
          [t("include_primary"), t(i.include_primary === false || r.primary_missing ? "rep_no" : "rep_yes")],
        ];
      case "ct":
        return [
          ...(i.exams as { exam: string; dlp: number; exams: number }[]).map((e): [string, ReactNode] => [
            exam(e.exam), <Q key="" v={`${e.exams} × ${e.dlp}`} u="mGy·cm" />]),
          [t("distance_scanner_barrier"), <Q key="" v={i.distance} u="m" />],
          [t("ct_kvp"), <Q key="" v={i.kvp} u="kVp" />],
        ];
      case "linac":
        return [
          [t("rep_barrier_type"), t(i.barrier_type === "secondary" ? "barrier_secondary" : "barrier_primary")],
          [t("maximum_energy"), <Q key="" v={i.energy} />],
          [t("workload_isocentre"), <Q key="" v={i.workload} />],
          [t("distance_isocentre_primary"), <Q key="" v={i.d_primary} u="m" />],
          [t("distance_isocentre_secondary"), <Q key="" v={i.d_secondary} u="m" />],
          [t("use_factor"), <Q key="" v={i.use_factor} />],
          [t("imrt_factor"), <Q key="" v={i.imrt} />],
          [t("scatter_angle"), <Q key="" v={`${i.scatter_angle}°`} />],
        ];
      default: {
        const iodine = modality.builder === "i131";
        return [
          [iodine ? t("retained_activity") : t("activity_room", { nuclide: modality.nuclide ?? "" }), <Q key="" v={i.activity} u="mCi" />],
          [iodine ? t("distance_patient_barrier") : t("distance_source_barrier"), <Q key="" v={i.distance} u="m" />],
          [t("occupied_hours"), <Q key="" v={i.hours} u="h" />],
        ];
      }
    }
  })();

  const component = (n: string) => (t(`comp_${n}`) === `comp_${n}` ? term(n) : t(`comp_${n}`));

  return (
    <Report title={t("rep_calc_title")} subtitle={term(modality.label)} build={a.build} link={link} onClose={onClose}>
      <ReportVerdict
        status={r.status}
        text={t(`status_${r.status}_p`)}
        facts={[
          [`${t("transmitted")} · ${a.unit}`, <Num key="" v={r.transmitted} />],
          [`${t("goal_t")} · ${a.goal.unit}`, <Num key="" v={r.goal_over_T} />],
          [t("margin"), r.margin === null ? "∞" : <>×<Num v={r.margin} /></>],
        ]}
      />
      {r.primary_missing && <p className="report-block mt-3 rounded-lg bg-review-bg p-3 font-medium">{t("primary_missing")}</p>}
      {r.review_reasons.length > 0 && (
        <Block title={t("rep_review_reasons")}><EnglishList items={r.review_reasons} /></Block>
      )}

      <Block title={t("rep_inputs")}>
        <Pairs rows={[[t("group"), term(modality.group)], [t("modality"), term(modality.label)], ...inputs]} />
      </Block>

      <Block title={t("step_goal")}>
        <Pairs rows={[
          [t("regulatory_framework"), term(cat.frameworks[design.framework])],
          [t("area_classification"), term(design.area_type === "controlled" ? "Controlled" : "Uncontrolled / Public")],
          [t("rep_goal_p"), <Q key="" v={<Num v={a.goal.P_weekly} />} u={a.goal.unit} />],
          [t("applied_occupancy"), <Q key="" v={a.goal.occupancy} />],
        ]} />
        {!a.unit.startsWith(a.goal.unit) && <p className="mt-2 text-[11px] text-muted">{t("rep_unit_note")}</p>}
        {design.custom_goal !== null
          ? <p className="mt-2 text-[11px] font-medium text-review">{t("rep_custom_goal")}</p>
          : <p className="mt-2 text-[11px] text-muted" dir="ltr">{a.goal.basis}</p>}
      </Block>

      <Block title={t("rep_barrier")}>
        <Table
          head={[t("rep_order"), t("col_material"), t("thickness_mm")]}
          start={[1]}
          rows={r.layers.map((l, k) => [k === 0 ? `1 · ${t("source_side")}` : k + 1, matLabel(l.material), <Q key="" v={l.thickness} />])}
        />
        {r.layers.length === 0 && <p className="mt-2">{t("rep_no_barrier")}</p>}
        {r.skipped.length > 0 && (
          <p className="mt-2 font-medium text-fail">{t("rep_skipped", { list: r.skipped.map(matLabel).join(", ") })}</p>
        )}
        <div className="mt-2">
          <Pairs rows={[
            [t("areal"), <Q key="" v={<Num v={r.areal_density} />} u="kg/m²" />],
            ...(r.equivalents.lead !== undefined ? [[t("pb_eq"), <Q key="" v={<Num v={r.equivalents.lead} />} u="mm" />] as [string, ReactNode]] : []),
            ...(r.equivalents.concrete !== undefined ? [[t("concrete_eq"), <Q key="" v={<Num v={r.equivalents.concrete} />} u="mm" />] as [string, ReactNode]] : []),
          ]} />
        </div>
      </Block>

      <Block title={`${t("components_h")} · ${a.unit}`}>
        <Table
          head={[t("rep_component"), t("comp_unshielded"), t("comp_transmission"), t("comp_transmitted")]}
          rows={[
            ...r.components.map((c) => [component(c.name), <Num key="" v={c.unshielded} />, <Num key="" v={c.transmission} />, <Num key="" v={c.transmitted} />]),
            [<strong key="">{t("rep_total")}</strong>, "", "", <strong key=""><Num v={r.transmitted} /></strong>],
          ]}
        />
        <div className="mt-2"><EnglishList items={r.components.map((c) => <><strong>{c.name}</strong>: {c.detail}</>)} /></div>
      </Block>

      {a.profile.length > 0 && (
        <div className="report-block mx-auto mt-5 max-w-[540px]">
          <DepthChart a={a} layers={r.layers.map((l, id) => ({ id, ...l }))} />
        </div>
      )}

      <Block title={t("options_h")}>
        <p className="mb-2 text-[11px] text-muted">{t("options_sub")}</p>
        <Table
          head={[t("col_material"), t("col_build"), t("col_cost"), t("col_load"), t("column_status")]}
          rows={a.options.map((o) => {
            const tags = [o.cheapest && t("best_cheapest"), o.lightest && t("best_lightest"), o.thinnest && t("best_thinnest"), o.review && t("legend_review")].filter(Boolean).join(" · ");
            if (o.already_met) return [matLabel(o.material), t("not_needed"), "—", "—", tags];
            if (!o.feasible) return [matLabel(o.material), <span key=""><Q v={`>${o.preferred_mm}`} u="mm" /> · {t("cannot_meet")}</span>, "—", "—", tags];
            return [matLabel(o.material), <Q key="" v={o.preferred_mm} u="mm" />, <Q key="" v={`$${Math.round(o.cost).toLocaleString("en-US")}`} />,
              <Q key="" v={Math.round(o.weight).toLocaleString("en-US")} u="kg/m²" />, tags];
          })}
        />
      </Block>

      {r.notes.length > 0 && <Block flow title={t("rep_notes")}><EnglishList items={r.notes} /></Block>}
      <Block flow title={t("rep_references")}><EnglishList ordered items={a.references.map((x) => x.text)} /></Block>
    </Report>
  );
}
