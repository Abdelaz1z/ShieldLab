// Dose map around the room from the engine's own numbers: the unshielded weekly dose at 1 m
// (point source, inverse square) times the broad-beam transmission of whichever barrier the
// straight line from the source crosses. Normal-incidence transmission is used for every
// angle, which overestimates the dose behind a wall seen obliquely (a conservative map).
import type { PathResult, RoomAssessment, RoomDesign, WallId } from "./types";

export type FieldGrid = {
  minX: number; minY: number; maxX: number; maxY: number;
  nx: number; ny: number;
  dose: Float32Array; // mSv/week, row 0 = south edge
};

export const FIELD_MARGIN = 2.0;
export const LOG_MIN = -4; // 1e-4 mSv/week
export const LOG_MAX = 1; //  10 mSv/week

type Barrier = { B: number; from: number; to: number };

function barriers(design: RoomDesign, a: RoomAssessment) {
  const byWall: Record<WallId, { wall: number; openings: Barrier[] }> = {
    N: { wall: 1, openings: [] }, E: { wall: 1, openings: [] }, S: { wall: 1, openings: [] }, W: { wall: 1, openings: [] },
  };
  const paths = [...a.paths];
  for (const w of design.walls) {
    const wp = paths.find((p) => p.wall === w.id && p.kind === "wall");
    byWall[w.id].wall = wp?.B ?? 1;
    const ops = paths.filter((p) => p.wall === w.id && p.kind !== "wall");
    w.openings.forEach((o, i) => {
      const p: PathResult | undefined = ops[i];
      // A duct is outside the analytical model (no B): show the wall behind it, flagged in the table.
      const B = o.kind === "duct" ? byWall[w.id].wall : p?.B ?? 1;
      byWall[w.id].openings.push({ B, from: o.center_along_wall_m - o.width_m / 2, to: o.center_along_wall_m + o.width_m / 2 });
    });
  }
  return byWall;
}

export function computeField(design: RoomDesign, a: RoomAssessment, res = 0.05): FieldGrid {
  const { width_m: W, length_m: L } = design.room;
  const { x_m: sx, y_m: sy } = design.source;
  const minX = -FIELD_MARGIN, minY = -FIELD_MARGIN, maxX = W + FIELD_MARGIN, maxY = L + FIELD_MARGIN;
  const nx = Math.max(2, Math.round((maxX - minX) / res));
  const ny = Math.max(2, Math.round((maxY - minY) / res));
  const dose = new Float32Array(nx * ny);
  const bw = barriers(design, a);
  const U = a.unshielded_1m;

  for (let j = 0; j < ny; j++) {
    const y = minY + (j + 0.5) * ((maxY - minY) / ny);
    for (let i = 0; i < nx; i++) {
      const x = minX + (i + 0.5) * ((maxX - minX) / nx);
      const dx = x - sx, dy = y - sy;
      const r2 = Math.max(dx * dx + dy * dy, 0.04); // closer than 0.2 m: hold the value
      let B = 1;
      if (x < 0 || x > W || y < 0 || y > L) {
        // first room boundary the ray leaves through
        let t = Infinity, wall: WallId = "N", along = 0;
        if (dx > 0) { const tt = (W - sx) / dx; if (tt < t) { t = tt; wall = "E"; along = sy + tt * dy; } }
        if (dx < 0) { const tt = -sx / dx; if (tt < t) { t = tt; wall = "W"; along = sy + tt * dy; } }
        if (dy > 0) { const tt = (L - sy) / dy; if (tt < t) { t = tt; wall = "N"; along = sx + tt * dx; } }
        if (dy < 0) { const tt = -sy / dy; if (tt < t) { t = tt; wall = "S"; along = sx + tt * dx; } }
        const w = bw[wall];
        const op = w.openings.find((o) => along >= o.from && along <= o.to);
        B = op ? op.B : w.wall;
      }
      dose[j * nx + i] = (U / r2) * B;
    }
  }
  return { minX, minY, maxX, maxY, nx, ny, dose };
}

// navy -> teal -> sky -> cream -> amber -> red, on log10(dose)
const STOPS: [number, [number, number, number]][] = [
  [0.0, [16, 42, 67]],
  [0.3, [11, 114, 133]],
  [0.5, [95, 195, 207]],
  [0.65, [255, 244, 214]],
  [0.82, [240, 166, 60]],
  [1.0, [217, 68, 59]],
];

export function colorFor(dose: number): [number, number, number] {
  const v = Math.log10(Math.max(dose, 1e-12));
  const u = Math.min(1, Math.max(0, (v - LOG_MIN) / (LOG_MAX - LOG_MIN)));
  for (let k = 1; k < STOPS.length; k++) {
    if (u <= STOPS[k][0]) {
      const [u0, c0] = STOPS[k - 1];
      const [u1, c1] = STOPS[k];
      const f = (u - u0) / (u1 - u0);
      return [c0[0] + f * (c1[0] - c0[0]), c0[1] + f * (c1[1] - c0[1]), c0[2] + f * (c1[2] - c0[2])];
    }
  }
  return STOPS[STOPS.length - 1][1];
}

export const LEGEND_GRADIENT = `linear-gradient(to right, ${STOPS.map(([u, c]) => `rgb(${c.join(",")}) ${u * 100}%`).join(", ")})`;

const SOLID: [number, number, number] = [214, 222, 230];

/** The U-Net dose field as the engine returns it (plan slice at source height, mSv/week). */
export type SimResult = {
  nx: number; ny: number; minX: number; minY: number; maxX: number; maxY: number;
  dose: (number | null)[];
  shell_p95: number | null;
  material: string;
  wall_mm: number[];
  warnings: string[];
  error?: string;
};

export function simGrid(r: SimResult): FieldGrid {
  const dose = new Float32Array(r.nx * r.ny);
  r.dose.forEach((v, k) => { dose[k] = v == null ? NaN : v; });
  return { minX: r.minX, minY: r.minY, maxX: r.maxX, maxY: r.maxY, nx: r.nx, ny: r.ny, dose };
}

/** Paint the grid into a canvas, north up. */
export function paintField(f: FieldGrid, alpha = 230): HTMLCanvasElement {
  const c = document.createElement("canvas");
  c.width = f.nx;
  c.height = f.ny;
  const ctx = c.getContext("2d")!;
  const img = ctx.createImageData(f.nx, f.ny);
  for (let j = 0; j < f.ny; j++) {
    const row = f.ny - 1 - j; // canvas row 0 = north
    for (let i = 0; i < f.nx; i++) {
      const d = f.dose[j * f.nx + i];
      const [r, g, b] = Number.isFinite(d) ? colorFor(d) : SOLID; // solid (wall) cells of a simulated field
      const k = (row * f.nx + i) * 4;
      img.data[k] = r; img.data[k + 1] = g; img.data[k + 2] = b; img.data[k + 3] = alpha;
    }
  }
  ctx.putImageData(img, 0, 0);
  return c;
}

export function doseAt(f: FieldGrid, x: number, y: number) {
  const i = Math.floor(((x - f.minX) / (f.maxX - f.minX)) * f.nx);
  const j = Math.floor(((y - f.minY) / (f.maxY - f.minY)) * f.ny);
  if (i < 0 || j < 0 || i >= f.nx || j >= f.ny) return null;
  const d = f.dose[j * f.nx + i];
  return Number.isFinite(d) ? d : null;
}
