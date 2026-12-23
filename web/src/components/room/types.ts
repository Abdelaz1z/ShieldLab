// The Room Designer's data model: the same JSON schema as shieldlab.room.model.RoomDesign,
// so a design saved here opens in the desktop app and the other way round.

export type WallId = "N" | "E" | "S" | "W";
export const WALL_IDS: WallId[] = ["N", "E", "S", "W"];

export type Opening = {
  kind: "door" | "window" | "duct";
  center_along_wall_m: number;
  width_m: number;
  lead_equiv_mm: number;
  radius_mm: number;
};

export type Wall = {
  id: WallId;
  material1: string;
  thickness1_mm: number;
  material2: string | null;
  thickness2_mm: number;
  material3: string | null;
  thickness3_mm: number;
  adjacent: { name: string; occupancy_T: number; kind: "controlled" | "public"; design_goal_P_mSv_wk: number | null };
  openings: Opening[];
};

export type RoomDesign = {
  room: { width_m: number; length_m: number; height_m: number };
  source: { isotope: string; activity_MBq: number; patients_per_week: number; residence_min: number; x_m: number; y_m: number };
  walls: Wall[];
  framework: string;
  notes?: string;
  schema_version?: string;
};

export type Mode = "check" | "design";

export type RoomCatalog = {
  isotopes: string[];
  wall_materials: Record<string, string[]>;
  occupancy: { label: string; T: number }[];
  frameworks: Record<string, string>;
  materials: Record<string, { name: string }>;
};

export type PathStatus = "pass" | "review" | "fail";

export type PathResult = {
  wall: WallId;
  kind: "wall" | "door" | "window" | "duct" | "maze";
  label: string;
  pop: [number, number];
  d_pop: number;
  status: PathStatus;
  passes: boolean | null;
  dose: number | null;
  goal_over_T: number | null;
  margin: number | null;
  B_required: number | null;
  B: number | null;
  suggested_mm: number | null;
  material: string | null;
  note: string;
};

export type Option = { material: string; label: string; mm: number; cost_m2: number; weight_m2: number };

export type RoomAssessment = {
  error?: string;
  errors?: string[];
  status: "PASS" | "REVIEW" | "FAIL";
  message: string;
  critical: string | null;
  counts: { evaluated: number; unknown: number; failed: number };
  unshielded_1m: number;
  paths: PathResult[];
  costs: {
    error?: string;
    total_usd: number; cheapest_usd: number; saving_usd: number; weight_kg: number; priced: number; walls: number;
    by_wall: Record<string, { current: Option | null; cheapest: Option | null }>;
  };
  goals: Record<WallId, { P_weekly: number; unit: string }>;
  source_detail: string;
  references: { key: string; text: string }[];
  build: string;
};

export const STATUS_COLOR: Record<PathStatus, string> = { pass: "#0b7285", review: "#e09a1a", fail: "#d9443b" };

const wall = (id: WallId, name: string, T: number, kind: "controlled" | "public", t1: number, openings: Opening[] = [], m1 = "concrete"): Wall => ({
  id, material1: m1, thickness1_mm: t1, material2: null, thickness2_mm: 0, material3: null, thickness3_mm: 0,
  adjacent: { name, occupancy_T: T, kind, design_goal_P_mSv_wk: null }, openings,
});
const door = (at: number, pb = 2, w = 1.0): Opening => ({ kind: "door", center_along_wall_m: at, width_m: w, lead_equiv_mm: pb, radius_mm: 0 });
const win = (at: number, pb = 2, w = 1.0): Opening => ({ kind: "window", center_along_wall_m: at, width_m: w, lead_equiv_mm: pb, radius_mm: 0 });

/** Starting rooms. The PET room is the repository's representative example (examples/), less its duct. */
export const PRESETS: { key: string; design: RoomDesign }[] = [
  {
    key: "pet",
    design: {
      room: { width_m: 4.0, length_m: 3.5, height_m: 3.0 },
      source: { isotope: "F-18", activity_MBq: 555, patients_per_week: 30, residence_min: 60, x_m: 2.0, y_m: 1.75 },
      framework: "NCRP",
      walls: [
        wall("N", "Control room", 1, "controlled", 170, [win(2.0)]),
        wall("E", "Public corridor", 0.125, "public", 100, [door(1.2)]),
        wall("S", "Staff office", 0.5, "public", 100),
        wall("W", "Outdoor area", 0.025, "public", 0),
      ],
    },
  },
  {
    key: "gamma",
    design: {
      room: { width_m: 6.0, length_m: 5.0, height_m: 3.0 },
      source: { isotope: "Tc-99m", activity_MBq: 740, patients_per_week: 60, residence_min: 30, x_m: 3.0, y_m: 2.5 },
      framework: "NCRP",
      walls: [
        wall("N", "Reporting room", 1, "controlled", 100, [win(3.0, 1)]),
        wall("E", "Waiting area", 0.05, "public", 100, [door(1.5, 1)]),
        wall("S", "Office", 1, "public", 100),
        wall("W", "Corridor", 0.2, "public", 100),
      ],
    },
  },
  {
    key: "i131",
    design: {
      room: { width_m: 4.5, length_m: 4.0, height_m: 3.0 },
      source: { isotope: "I-131", activity_MBq: 3700, patients_per_week: 2, residence_min: 2880, x_m: 2.25, y_m: 2.6 },
      framework: "NCRP",
      walls: [
        wall("N", "Neighbouring ward room", 1, "public", 200),
        wall("E", "Nurse station", 1, "controlled", 200, [door(1.0, 6)]),
        wall("S", "Public corridor", 0.2, "public", 200),
        wall("W", "Outdoor area", 0.025, "public", 150),
      ],
    },
  },
  {
    key: "lu177",
    design: {
      room: { width_m: 4.0, length_m: 4.0, height_m: 3.0 },
      source: { isotope: "Lu-177", activity_MBq: 7400, patients_per_week: 4, residence_min: 360, x_m: 2.0, y_m: 2.0 },
      framework: "NCRP",
      walls: [
        wall("N", "Treatment room", 0.5, "controlled", 100),
        wall("E", "Corridor", 0.2, "public", 100, [door(1.0, 2)]),
        wall("S", "Office", 1, "public", 100),
        wall("W", "Toilet", 0.125, "public", 100),
      ],
    },
  },
];

export const clone = <T,>(v: T): T => JSON.parse(JSON.stringify(v));

export function wallSpan(d: RoomDesign, id: WallId) {
  return id === "N" || id === "S" ? d.room.width_m : d.room.length_m;
}

export function wallLayers(w: Wall): [string, number][] {
  const out: [string, number][] = [];
  if (w.thickness1_mm > 0) out.push([w.material1, w.thickness1_mm]);
  if (w.material2 && w.thickness2_mm > 0) {
    out.push([w.material2, w.thickness2_mm]);
    if (w.material3 && w.thickness3_mm > 0) out.push([w.material3, w.thickness3_mm]);
  }
  return out;
}

export function wallThicknessMm(w: Wall) {
  return wallLayers(w).reduce((s, [, t]) => s + t, 0);
}

/** Keep openings and the source inside the room after a resize. */
export function fitToRoom(d: RoomDesign): RoomDesign {
  const r = d.room;
  const s = { ...d.source, x_m: Math.min(Math.max(d.source.x_m, 0.05), r.width_m - 0.05), y_m: Math.min(Math.max(d.source.y_m, 0.05), r.length_m - 0.05) };
  const walls = d.walls.map((w) => {
    const span = wallSpan(d, w.id);
    return {
      ...w,
      openings: w.openings.map((o) => {
        const width = Math.min(o.width_m, span);
        const half = width / 2;
        return { ...o, width_m: width, center_along_wall_m: Math.min(Math.max(o.center_along_wall_m, half), span - half) };
      }),
    };
  });
  return { ...d, source: s, walls };
}

export const round = (v: number, step = 0.05) => Math.round(v / step) * step;
export const r2 = (v: number) => Math.round(v * 100) / 100;

export function encodeRoom(d: RoomDesign, mode: Mode) {
  const json = JSON.stringify({ d, m: mode });
  return btoa(unescape(encodeURIComponent(json))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}
export function decodeRoom(s: string): { d: RoomDesign; m: Mode } | null {
  try {
    const raw = JSON.parse(decodeURIComponent(escape(atob(s.replace(/-/g, "+").replace(/_/g, "/")))));
    if (!raw?.d?.room || !Array.isArray(raw.d.walls)) return null;
    return { d: raw.d, m: raw.m === "design" ? "design" : "check" };
  } catch {
    return null;
  }
}

const AREA_AR: Record<string, string> = {
  "Control room": "غرفة التحكم",
  "Public corridor": "ممر عام",
  "Staff office": "مكتب الموظفين",
  "Outdoor area": "منطقة خارجية",
  "Reporting room": "غرفة كتابة التقارير",
  "Waiting area": "منطقة الانتظار",
  Office: "مكتب",
  Corridor: "ممر",
  "Neighbouring ward room": "غرفة مجاورة في الجناح",
  "Nurse station": "محطة التمريض",
  "Treatment room": "غرفة علاج",
  Toilet: "دورة مياه",
};

/** Preset area names in the reader's language (they are free text once loaded). */
export function localisePreset(d: RoomDesign, lang: string): RoomDesign {
  if (lang !== "ar") return d;
  return { ...d, walls: d.walls.map((w) => ({ ...w, adjacent: { ...w.adjacent, name: AREA_AR[w.adjacent.name] ?? w.adjacent.name } })) };
}
