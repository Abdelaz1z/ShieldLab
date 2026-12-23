export type Modality = {
  key: string;
  group: string;
  label: string;
  builder: "diagnostic" | "ct" | "linac" | "radionuclide" | "i131";
  note?: string;
  nuclide?: string;
  [k: string]: unknown;
};

export type Catalog = {
  groups: string[];
  modalities: Modality[];
  kvp_options: number[];
  mv_options: string[];
  ct_kvp_options: number[];
  scatter_angles: number[];
  ct_dlp_defaults: Record<string, number>;
  frameworks: Record<string, string>;
  occupancy: { T: number; fraction: string; areas: string }[];
  materials: Record<string, { density: number; name: string }>;
  increments: Record<string, number>;
};

export type Layer = { id: number; material: string; thickness: number };

export type Design = {
  modality: string;
  inputs: Record<string, any>;
  framework: string;
  area_type: "controlled" | "uncontrolled";
  occupancyIdx: number;
  occupancy: number;
  custom_goal: number | null;
  layers: Layer[];
};

export type Option = {
  material: string; label: string; required_mm: number; preferred_mm: number;
  cost: number; cost_low: number; cost_high: number; weight: number;
  feasible: boolean; already_met: boolean; review: boolean; narrow_beam: boolean;
  cheapest: boolean; lightest: boolean; thinnest: boolean; note: string;
};

export type Assessment = {
  error?: string;
  unit: string;
  source: { name: string; unshielded: number; detail: string }[];
  materials: { key: string; narrow_beam: boolean; point_kernel: boolean }[];
  goal: { P_weekly: number; unit: string; basis: string; occupancy: number };
  result: {
    status: "PASS" | "REVIEW" | "FAIL";
    message: string;
    transmitted: number;
    goal_over_T: number;
    margin: number | null;
    review_reasons: string[];
    transmitted_secondary: number;
    barrier: string;
    layers: { material: string; thickness: number }[];
    skipped: string[];
    primary_missing: boolean;
    merged: string | null;
    areal_density: number;
    equivalents: Record<string, number>;
    components: { name: string; unshielded: number; transmission: number; transmitted: number; detail: string }[];
    notes: string[];
  };
  options: Option[];
  headline: string;
  profile: [number, number][];
  references: { key: string; text: string }[];
  build: string;
};

export const MATERIAL_COLORS: Record<string, string> = {
  lead: "#334e68",
  concrete: "#bcccdc",
  barite_concrete: "#9fb3c8",
  steel: "#627d98",
  gypsum: "#e4ebf1",
  plate_glass: "#c9eef2",
  lead_glass: "#8fd3dc",
  wood: "#d9b38c",
  brick: "#c97b63",
  water: "#9bd8de",
};

export function fmt(v: number | null | undefined, digits = 3): string {
  if (v === null || v === undefined || !isFinite(v)) return "∞";
  if (v === 0) return "0";
  const a = Math.abs(v);
  if (a >= 1e5 || a < 1e-3) return v.toExponential(2);
  if (a >= 100) return v.toFixed(0);
  return Number(v.toPrecision(digits)).toString();
}
