"use client";

import type { ReactNode } from "react";
import { useLang } from "@/lib/i18n";
import { Num } from "@/components/calc/results";
import { PlanEditor } from "@/components/room/PlanEditor";
import { LEGEND_GRADIENT, LOG_MAX, LOG_MIN, type FieldGrid, type SimResult } from "@/components/room/field";
import { STATUS_COLOR, type Mode, type PathResult, type RoomAssessment, type RoomCatalog, type RoomDesign } from "@/components/room/types";
import { Block, EnglishList, Pairs, Report, ReportVerdict, Table } from "./Report";

const Q = ({ v, u }: { v: ReactNode; u?: string }) => <span className="num">{v}{u ? ` ${u}` : ""}</span>;
const noop = () => {};

export type RoomSnapshot = {
  design: RoomDesign; result: RoomAssessment; mode: Mode; link: string;
  field: FieldGrid; sim?: { r: SimResult; grid: FieldGrid };
};

export function RoomReport({ snap, cat, matLabel, unit, onClose }: {
  snap: RoomSnapshot; cat: RoomCatalog; matLabel: (k: string) => string; unit: string; onClose: () => void;
}) {
  const { t, term } = useLang();
  const { design, result: r, mode, link, field, sim } = snap;
  const s = design.source;

  // Same numbering as the inspector: "East · Door 2" is the second opening of the east wall.
  const label = (p: PathResult) => {
    const w = t(`room_wall_${p.wall}`);
    if (p.kind === "wall") return w;
    const ops = r.paths.filter((x) => x.wall === p.wall && x.kind !== "wall");
    return `${w} · ${t(`room_kind_${p.kind}`)}${ops.length > 1 ? ` ${ops.indexOf(p) + 1}` : ""}`;
  };
  const crit = r.paths.find((p) => p.label === r.critical);
  const openings = design.walls.flatMap((w) => w.openings.map((o, i) => ({ w, o, i })));
  const notes = r.paths.filter((p) => p.note).map((p) => <><strong>{p.label}</strong>: {p.note}</>);
  const c = r.costs;
  const usd = (v: number) => `$${Math.round(v).toLocaleString("en-US")}`;

  const plan = (grid: FieldGrid) => (
    <>
      <div className="overflow-hidden rounded-lg border border-line bg-[#f7f9fb]">
        <PlanEditor readOnly design={design} onChange={noop} assessment={r} field={grid} showField selected={{ wall: "N", opening: -1 }} onSelect={noop} />
      </div>
      <div className="mt-2 flex items-center gap-3 text-[11px] text-muted">
        <span>{t("room_dose_legend")}</span>
        <div className="flex-1" dir="ltr">
          <div className="h-2 rounded-full" style={{ background: LEGEND_GRADIENT }} />
          <div className="num mt-0.5 flex justify-between">
            {Array.from({ length: LOG_MAX - LOG_MIN + 1 }, (_, k) => LOG_MIN + k).map((e) => (
              <span key={e}>{e === 0 ? "1" : <>10<sup>{e}</sup></>}</span>
            ))}
          </div>
        </div>
        <span className="num">{unit}</span>
      </div>
    </>
  );

  return (
    <Report title={t("rep_room_title")} subtitle={`${s.isotope} · ${t(mode === "check" ? "existing_check" : "shielding_design")}`} build={r.build} link={link} onClose={onClose}>
      <ReportVerdict
        status={r.status}
        text={t(`room_status_${r.status}`)}
        facts={[
          [t("room_paths_evaluated"), <Q key="" v={r.counts.evaluated} />],
          [t("room_paths_failed"), <Q key="" v={r.counts.failed} />],
          [t("room_critical"), crit ? <>{label(crit)}{crit.margin !== null && <> (×<Num v={crit.margin} />)</>}</> : "—"],
        ]}
      />
      {r.counts.unknown > 0 && <p className="mt-2 font-medium text-review">{t("room_paths_unknown")}: <Q v={r.counts.unknown} /></p>}

      <Block title={t("rep_plan")}>
        {plan(field)}
        <p className="mt-1 text-[11px] text-muted">{t("room_field_note")}</p>
      </Block>

      <Block title={t("rep_results")}>
        <Table
          start={[1]}
          head={[t("room_col_path"), t("column_status"), `${t("room_col_dose")} (${unit})`, t("design_limit_pt"), t("margin"), ...(mode === "design" ? [t("room_col_suggested")] : [])]}
          rows={r.paths.map((p) => [
            <strong key="">{label(p)}</strong>,
            <span key="" className="font-semibold" style={{ color: STATUS_COLOR[p.status] }}>{t(p.dose === null ? "room_not_evaluated" : `legend_${p.status}`)}</span>,
            p.dose === null ? "—" : <Num key="" v={p.dose} />,
            p.goal_over_T === null ? "—" : <Num key="" v={p.goal_over_T} />,
            p.margin === null ? "—" : <>×<Num v={p.margin} /></>,
            ...(mode === "design" ? [p.suggested_mm === null ? "—" : <><Q v={p.suggested_mm} u="mm" /> {p.material ? matLabel(p.material) : ""}</>] : []),
          ])}
        />
        {r.paths.some((p) => p.kind === "duct") && <p className="mt-2 text-[11px] text-review">{t("room_duct_note")}</p>}
        <p className="mt-1 text-[11px] text-muted">{t("rep_pop_note")} {r.paths.some((p) => p.status === "review") && t("rep_review_rule")}</p>
      </Block>

      <Block title={t("rep_inputs")}>
        <Pairs rows={[
          [t("room_isotope"), <Q key="" v={s.isotope} />],
          [t("activity_patient"), <Q key="" v={s.activity_MBq} u="MBq" />],
          [t("patients_per_week"), <Q key="" v={s.patients_per_week} />],
          [t("residence_patient"), <Q key="" v={s.residence_min} u="min" />],
          [t("rep_dims"), <Q key="" v={`${design.room.width_m} × ${design.room.length_m} × ${design.room.height_m}`} u="m" />],
          [t("rep_source_pos"), <Q key="" v={`${s.x_m}, ${s.y_m}`} u="m" />],
          [t("regulatory_framework"), term(cat.frameworks[design.framework])],
          [t("rep_dose_1m"), <Q key="" v={<Num v={r.unshielded_1m} />} u="mSv/wk" />],
        ]} />
        <p className="mt-2 break-words text-[11px] text-muted" dir="ltr">{r.source_detail}</p>
      </Block>

      <Block title={t(mode === "design" ? "rep_walls_design" : "rep_walls")}>
        <Table
          start={[1, 2]}
          head={[t("room_kind_wall"), t(mode === "design" ? "col_material" : "rep_layers"), t("adjacent_area"), t("occupancy_t"), t("rep_goal_p")]}
          rows={design.walls.map((w) => {
            const layers = ([[w.material1, w.thickness1_mm], [w.material2, w.thickness2_mm], [w.material2 ? w.material3 : null, w.thickness3_mm]] as [string | null, number][])
              .filter(([m, mm]) => m && mm > 0);
            return [
              <strong key="">{t(`room_wall_${w.id}`)}</strong>,
              mode === "design" ? matLabel(w.material1)
                : layers.length ? layers.map(([m, mm], k) => <div key={k}><Q v={mm} u="mm" /> {matLabel(m!)}</div>) : t("rep_no_barrier"),
              <><bdi>{w.adjacent.name || "—"}</bdi> ({t(w.adjacent.kind === "controlled" ? "room_controlled" : "room_public")})</>,
              <Q key="" v={w.adjacent.occupancy_T} />,
              <><Q v={<Num v={r.goals[w.id].P_weekly} />} u={r.goals[w.id].unit} />{w.adjacent.design_goal_P_mSv_wk !== null && " *"}</>,
            ];
          })}
        />
        {design.walls.some((w) => w.adjacent.design_goal_P_mSv_wk !== null) && <p className="mt-2 text-[11px] font-medium text-review">* {t("rep_custom_goal")}</p>}
      </Block>

      {openings.length > 0 && (
        <Block title={t("openings_penetrations")}>
          <Table
            head={[t("room_col_path"), t("room_op_pos"), t("room_op_width"), t("room_op_pb")]}
            rows={openings.map(({ w, o, i }) => [
              `${t(`room_wall_${w.id}`)} · ${t(`room_kind_${o.kind}`)}${w.openings.length > 1 ? ` ${i + 1}` : ""}`,
              <Q key="" v={o.center_along_wall_m} u="m" />,
              o.kind === "duct" ? <Q key="" v={`r = ${o.radius_mm}`} u="mm" /> : <Q key="" v={o.width_m} u="m" />,
              o.kind === "duct" ? "—" : <Q key="" v={o.lead_equiv_mm} u="mm Pb" />,
            ])}
          />
        </Block>
      )}

      {sim && (
        <Block title={`${t("room_sim_title")} (${t("room_sim_badge")})`}>
          {plan(sim.grid)}
          <p className="mt-2 text-[11px] text-muted">
            {sim.r.shell_p95 != null && <>{t("room_sim_p95")}: <strong className="text-navy"><Q v={<Num v={sim.r.shell_p95} />} u="mSv/wk" /></strong>. </>}
            {t("room_sim_note").replace("{material}", matLabel(sim.r.material))}
          </p>
          {sim.r.warnings.length > 0 && <EnglishList items={sim.r.warnings} />}
        </Block>
      )}

      {!c.error && c.priced > 0 && (
        <Block title={t("rep_cost")}>
          <Pairs rows={[
            [t("room_cost_total"), <Q key="" v={usd(c.total_usd)} />],
            [t("room_cost_cheapest"), <Q key="" v={usd(c.cheapest_usd)} />],
            [t("room_cost_weight"), <Q key="" v={Math.round(c.weight_kg).toLocaleString("en-US")} u="kg" />],
          ]} />
          <p className="mt-1 text-[11px] text-muted">{t("room_cost_note", { n: c.priced, total: c.walls })}</p>
        </Block>
      )}

      {notes.length > 0 && <Block flow title={t("rep_notes")}><EnglishList items={notes} /></Block>}
      <Block flow title={t("rep_references")}><EnglishList ordered items={r.references.map((x) => x.text)} /></Block>
    </Report>
  );
}
