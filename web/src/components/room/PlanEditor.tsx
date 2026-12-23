"use client";

import { useEffect, useId, useMemo, useRef, useState } from "react";
import { useLang } from "@/lib/i18n";
import { MATERIAL_COLORS, fmt } from "@/components/calc/types";
import { doseAt, paintField, type FieldGrid } from "./field";
import {
  STATUS_COLOR, fitToRoom, r2, round, wallSpan, wallThicknessMm,
  type PathResult, type RoomAssessment, type RoomDesign, type WallId,
} from "./types";

const K = 100; // viewBox units per metre
const PAD = 1.35; // metres shown around the room

type Drag =
  | { kind: "source" }
  | { kind: "resize"; x: boolean; y: boolean }
  | { kind: "opening"; wall: WallId; index: number };

export type Selection = { wall: WallId; opening: number | null };

export function PlanEditor({
  design, onChange, assessment, field, showField, selected, onSelect, readOnly = false,
}: {
  design: RoomDesign;
  onChange: (d: RoomDesign) => void;
  assessment?: RoomAssessment;
  field?: FieldGrid;
  showField: boolean;
  selected: Selection;
  onSelect: (s: Selection) => void;
  /** A still drawing for the report: no handles, hints or dragging, sized for a printed page. */
  readOnly?: boolean;
}) {
  const { t, lang } = useLang();
  const svg = useRef<SVGSVGElement>(null);
  const uid = useId();
  const [drag, setDrag] = useState<Drag | null>(null);
  const [hover, setHover] = useState<{ x: number; y: number } | null>(null);
  const [px, setPx] = useState(1); // viewBox units per screen pixel

  const { width_m: W, length_m: L } = design.room;
  const minX = -PAD, minY = -PAD, maxX = W + PAD, maxY = L + PAD;
  const vbW = (maxX - minX) * K, vbH = (maxY - minY) * K;
  const X = (x: number) => (x - minX) * K;
  const Y = (y: number) => (maxY - y) * K;

  useEffect(() => {
    const el = svg.current;
    if (readOnly) return setPx(vbW / 660);
    if (!el) return;
    const ro = new ResizeObserver(() => setPx(vbW / Math.max(el.clientWidth, 1)));
    ro.observe(el);
    return () => ro.disconnect();
  }, [vbW, readOnly]);

  const fieldUrl = useMemo(() => (field && showField ? paintField(field, 255).toDataURL() : null), [field, showField]);

  const toWorld = (e: React.PointerEvent) => {
    const el = svg.current!;
    const pt = el.createSVGPoint();
    pt.x = e.clientX;
    pt.y = e.clientY;
    const p = pt.matrixTransform(el.getScreenCTM()!.inverse());
    return { x: p.x / K + minX, y: maxY - p.y / K };
  };

  const begin = (d: Drag) => (e: React.PointerEvent) => {
    e.stopPropagation();
    (e.target as Element).setPointerCapture?.(e.pointerId);
    setDrag(d);
  };

  const move = (e: React.PointerEvent) => {
    const p = toWorld(e);
    setHover(p);
    if (!drag) return;
    if (drag.kind === "source") {
      onChange({ ...design, source: { ...design.source, x_m: r2(Math.min(W - 0.1, Math.max(0.1, round(p.x)))), y_m: r2(Math.min(L - 0.1, Math.max(0.1, round(p.y)))) } });
    } else if (drag.kind === "resize") {
      const room = { ...design.room };
      if (drag.x) room.width_m = r2(Math.min(20, Math.max(1.5, round(p.x, 0.1))));
      if (drag.y) room.length_m = r2(Math.min(20, Math.max(1.5, round(p.y, 0.1))));
      onChange(fitToRoom({ ...design, room }));
    } else {
      const span = wallSpan(design, drag.wall);
      const along = drag.wall === "N" || drag.wall === "S" ? p.x : p.y;
      onChange({
        ...design,
        walls: design.walls.map((w) =>
          w.id !== drag.wall ? w : {
            ...w,
            openings: w.openings.map((o, i) => {
              if (i !== drag.index) return o;
              const half = o.width_m / 2;
              return { ...o, center_along_wall_m: r2(Math.min(span - half, Math.max(half, round(along)))) };
            }),
          },
        ),
      });
    }
  };

  const status = (wall: WallId, kind: string, idx = 0): PathResult | undefined => {
    if (!assessment) return undefined;
    const rows = assessment.paths.filter((p) => p.wall === wall);
    return kind === "wall" ? rows.find((p) => p.kind === "wall") : rows.filter((p) => p.kind !== "wall")[idx];
  };

  const fs = (n: number) => n * px; // screen px -> viewBox units
  const wallName = (id: WallId) => t(`room_wall_${id}`);
  const hoverDose = hover && field ? doseAt(field, hover.x, hover.y) : null;
  const unit = lang === "ar" ? "mSv/أسبوع" : "mSv/wk";

  return (
    <div className="relative">
      <svg
        ref={svg}
        viewBox={`0 0 ${vbW} ${vbH}`}
        className={readOnly ? "pointer-events-none block h-auto max-h-[440px] w-full" : "block h-auto w-full touch-none select-none"}
        style={{ direction: "ltr" }}
        onPointerMove={move}
        onPointerUp={() => setDrag(null)}
        onPointerLeave={() => { setHover(null); }}
        role="img"
        aria-label={t("room_plan_aria")}
      >
        <defs>
          <pattern id={`${uid}grid`} width={50} height={50} patternUnits="userSpaceOnUse" x={X(0)} y={Y(0)}>
            <path d="M50 0H0V50" fill="none" stroke="#d9e2ec" strokeWidth={fs(0.75)} />
          </pattern>
          <clipPath id={`${uid}view`}><rect width={vbW} height={vbH} /></clipPath>
        </defs>
        <rect width={vbW} height={vbH} fill="#f7f9fb" />
        {fieldUrl && field ? (
          <image
            href={fieldUrl}
            x={X(field.minX)}
            y={Y(field.maxY)}
            width={(field.maxX - field.minX) * K}
            height={(field.maxY - field.minY) * K}
            preserveAspectRatio="none"
            clipPath={`url(#${uid}view)`}
            style={{ imageRendering: "auto" }}
            opacity={0.92}
          />
        ) : (
          <rect width={vbW} height={vbH} fill={`url(#${uid}grid)`} />
        )}

        {/* walls: drawn outside the room's inner face, at their real thickness (min 8 cm on screen) */}
        {design.walls.map((w) => {
          const tk = Math.max(wallThicknessMm(w) / 1000, 0.08);
          const st = status(w.id, "wall");
          const col = st ? STATUS_COLOR[st.status] : "#829ab1";
          const fill = wallThicknessMm(w) > 0 ? MATERIAL_COLORS[w.material1] ?? "#bcccdc" : "#ffffff";
          const sel = selected.wall === w.id && selected.opening === null;
          const rect =
            w.id === "N" ? { x: X(-tk), y: Y(L + tk), w: (W + 2 * tk) * K, h: tk * K }
            : w.id === "S" ? { x: X(-tk), y: Y(0), w: (W + 2 * tk) * K, h: tk * K }
            : w.id === "E" ? { x: X(W), y: Y(L), w: tk * K, h: L * K }
            : { x: X(-tk), y: Y(L), w: tk * K, h: L * K };
          return (
            <g key={w.id} className="cursor-pointer" onPointerDown={(e) => { e.stopPropagation(); onSelect({ wall: w.id, opening: null }); }}>
              <rect x={rect.x} y={rect.y} width={rect.w} height={rect.h} fill={fill}
                stroke={col} strokeWidth={fs(sel ? 3.5 : 2)} strokeDasharray={wallThicknessMm(w) > 0 ? undefined : `${fs(5)} ${fs(4)}`} />
            </g>
          );
        })}

        {/* openings */}
        {design.walls.flatMap((w) =>
          w.openings.map((o, i) => {
            const st = status(w.id, "open", i);
            const col = st ? STATUS_COLOR[st.status] : "#829ab1";
            const tk = Math.max(wallThicknessMm(w) / 1000, 0.08);
            const a = o.center_along_wall_m - o.width_m / 2;
            const b = o.center_along_wall_m + o.width_m / 2;
            const horiz = w.id === "N" || w.id === "S";
            const box = horiz
              ? { x: X(a), y: w.id === "N" ? Y(L + tk) : Y(0), w: o.width_m * K, h: tk * K }
              : { x: w.id === "E" ? X(W) : X(-tk), y: Y(b), w: tk * K, h: o.width_m * K };
            const sel = selected.wall === w.id && selected.opening === i;
            // door swing, drawn into the room from the hinge at `a`
            const swing = (() => {
              if (o.kind !== "door") return null;
              const r = o.width_m * K;
              if (w.id === "N") return `M${X(a)} ${Y(L)} L${X(a)} ${Y(L) + r} A${r} ${r} 0 0 0 ${X(b)} ${Y(L)}`;
              if (w.id === "S") return `M${X(a)} ${Y(0)} L${X(a)} ${Y(0) - r} A${r} ${r} 0 0 1 ${X(b)} ${Y(0)}`;
              if (w.id === "E") return `M${X(W)} ${Y(a)} L${X(W) - r} ${Y(a)} A${r} ${r} 0 0 1 ${X(W)} ${Y(b)}`;
              return `M${X(0)} ${Y(a)} L${X(0) + r} ${Y(a)} A${r} ${r} 0 0 0 ${X(0)} ${Y(b)}`;
            })();
            return (
              <g key={`${w.id}${i}`} className="cursor-grab active:cursor-grabbing"
                onPointerDown={(e) => { onSelect({ wall: w.id, opening: i }); begin({ kind: "opening", wall: w.id, index: i })(e); }}>
                {swing && <path d={swing} fill="none" stroke={col} strokeWidth={fs(1.2)} strokeDasharray={`${fs(4)} ${fs(3)}`} />}
                {o.kind === "duct" ? (
                  <circle cx={horiz ? X(o.center_along_wall_m) : box.x + box.w / 2} cy={horiz ? box.y + box.h / 2 : Y(o.center_along_wall_m)}
                    r={fs(7)} fill="#fff" stroke={col} strokeWidth={fs(sel ? 3.5 : 2.2)} />
                ) : (
                  <rect x={box.x} y={box.y} width={box.w} height={box.h}
                    fill={o.kind === "window" ? "#d8f1f4" : "#ffffff"} stroke={col} strokeWidth={fs(sel ? 3.5 : 2.2)} />
                )}
                {o.kind === "window" && (
                  horiz
                    ? <line x1={box.x} x2={box.x + box.w} y1={box.y + box.h / 2} y2={box.y + box.h / 2} stroke={col} strokeWidth={fs(1)} />
                    : <line y1={box.y} y2={box.y + box.h} x1={box.x + box.w / 2} x2={box.x + box.w / 2} stroke={col} strokeWidth={fs(1)} />
                )}
              </g>
            );
          }),
        )}

        {/* points of protection */}
        {assessment?.paths.map((p, i) =>
          p.kind === "maze" ? null : (
            <g key={i} pointerEvents="none">
              <circle cx={X(p.pop[0])} cy={Y(p.pop[1])} r={fs(5.5)} fill="#fff" stroke={STATUS_COLOR[p.status]} strokeWidth={fs(2.2)} />
              <circle cx={X(p.pop[0])} cy={Y(p.pop[1])} r={fs(2.2)} fill={STATUS_COLOR[p.status]} />
            </g>
          ),
        )}

        {/* wall labels */}
        {design.walls.map((w) => {
          const st = status(w.id, "wall");
          const tk = Math.max(wallThicknessMm(w) / 1000, 0.08) + 0.55; // beyond the point of protection (0.3 m)
          const pos =
            w.id === "N" ? { x: X(W / 2), y: Y(L + tk), rot: 0 }
            : w.id === "S" ? { x: X(W / 2), y: Y(-tk) + fs(12), rot: 0 }
            : w.id === "E" ? { x: X(W + tk) + fs(6), y: Y(L / 2), rot: 90 }
            : { x: X(-tk) - fs(6), y: Y(L / 2), rot: -90 };
          return (
            <text key={w.id} x={pos.x} y={pos.y} textAnchor="middle" fontSize={fs(12)} fill="#243b53"
              transform={pos.rot ? `rotate(${pos.rot} ${pos.x} ${pos.y})` : undefined} pointerEvents="none"
              direction={lang === "ar" ? "rtl" : "ltr"}>
              <tspan fontWeight={600}>{wallName(w.id)}</tspan>
              <tspan fill="#52667a">{` · ${w.adjacent.name || "—"}`}</tspan>
              {st && <tspan fill={STATUS_COLOR[st.status]} fontWeight={700}>{`  ${t(`legend_${st.status}`)}`}</tspan>}
            </text>
          );
        })}

        {/* dimensions */}
        <g pointerEvents="none" fill="#52667a" fontSize={fs(11)} className="num">
          <text x={X(W / 2)} y={Y(0) - fs(8)} textAnchor="middle">{`${W.toFixed(2)} m`}</text>
          <text x={X(0) + fs(8)} y={Y(L / 2)} textAnchor="start" dominantBaseline="middle">{`${L.toFixed(2)} m`}</text>
        </g>

        {/* resize handles */}
        {!readOnly && <g fill="#fff" stroke="#102a43" strokeWidth={fs(1.6)}>
          <rect className="cursor-ew-resize" x={X(W) - fs(6)} y={Y(L / 2) - fs(14)} width={fs(12)} height={fs(28)} rx={fs(4)}
            onPointerDown={begin({ kind: "resize", x: true, y: false })} />
          <rect className="cursor-ns-resize" x={X(W / 2) - fs(14)} y={Y(L) - fs(6)} width={fs(28)} height={fs(12)} rx={fs(4)}
            onPointerDown={begin({ kind: "resize", x: false, y: true })} />
          <circle className="cursor-nesw-resize" cx={X(W)} cy={Y(L)} r={fs(8)} onPointerDown={begin({ kind: "resize", x: true, y: true })} />
        </g>}

        {/* source */}
        <g className="cursor-grab active:cursor-grabbing" onPointerDown={begin({ kind: "source" })}>
          <circle cx={X(design.source.x_m)} cy={Y(design.source.y_m)} r={fs(22)} fill="#f2c94c" opacity={0.25}>
            {!readOnly && <animate attributeName="r" values={`${fs(14)};${fs(26)};${fs(14)}`} dur="2.4s" repeatCount="indefinite" />}
          </circle>
          <circle cx={X(design.source.x_m)} cy={Y(design.source.y_m)} r={fs(11)} fill="#102a43" stroke="#f2c94c" strokeWidth={fs(2.5)} />
          <path
            transform={`translate(${X(design.source.x_m)} ${Y(design.source.y_m)}) scale(${fs(0.55)})`}
            d="M0 -3a3 3 0 1 1 0 6a3 3 0 1 1 0-6M-2.5 -5.5L-9 -12A14 14 0 0 1 9 -12L2.5 -5.5ZM5.8 2.2L13 5.2A14 14 0 0 1 4 15L1 7ZM-5.8 2.2L-13 5.2A14 14 0 0 0 -4 15L-1 7Z"
            fill="#f2c94c"
          />
        </g>
      </svg>

      {!readOnly && <div className="pointer-events-none absolute bottom-2 start-2 rounded-lg bg-white/90 px-2.5 py-1.5 text-[11px] text-navy-3 shadow-sm backdrop-blur">
        {hover ? (
          <span className="num" dir="ltr">
            {hover.x.toFixed(2)}, {hover.y.toFixed(2)} m
            {hoverDose !== null && showField ? ` · ${fmt(hoverDose)} ${unit}` : ""}
          </span>
        ) : (
          t("room_plan_hint")
        )}
      </div>}
    </div>
  );
}
