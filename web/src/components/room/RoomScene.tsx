"use client";

import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { Html, OrbitControls, RoundedBox } from "@react-three/drei";
import { useEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import { MATERIAL_COLORS } from "@/components/calc/types";
import { paintField, type FieldGrid } from "./field";
import { STATUS_COLOR, wallSpan, wallThicknessMm, type PathResult, type RoomAssessment, type RoomDesign, type WallId } from "./types";

const CUT = 1.4; // section height: walls are cut here so the room stays readable from above
const WIN_SILL = 0.9;

type Labels = { wall: (id: WallId) => string; status: (s: string) => string; source: string };

function useFloor(field?: FieldGrid) {
  return useMemo(() => {
    if (!field) return null;
    const canvas = paintField(field, 255);
    const ctx = canvas.getContext("2d")!;
    const img = ctx.getImageData(0, 0, canvas.width, canvas.height);
    const fade = 0.9; // metres of fade at the floor's edge
    const cw = (field.maxX - field.minX) / field.nx, ch = (field.maxY - field.minY) / field.ny;
    for (let r = 0; r < canvas.height; r++) {
      for (let c = 0; c < canvas.width; c++) {
        const e = Math.min(c * cw, (canvas.width - c) * cw, r * ch, (canvas.height - r) * ch);
        img.data[(r * canvas.width + c) * 4 + 3] = 255 * Math.min(1, e / fade);
      }
    }
    ctx.putImageData(img, 0, 0);
    const tex = new THREE.CanvasTexture(canvas);
    tex.colorSpace = THREE.SRGBColorSpace;
    return tex;
  }, [field]);
}

/** Plan (x east, y north, metres) -> scene (x, z) with the room centred and north at -z. */
function toScene(d: RoomDesign, x: number, y: number): [number, number] {
  return [x - d.room.width_m / 2, -(y - d.room.length_m / 2)];
}

function Block({ at, size, color, status, emissive = 0 }: {
  at: [number, number, number]; size: [number, number, number]; color: string; status?: string; emissive?: number;
}) {
  return (
    <group position={at}>
      <mesh castShadow receiveShadow>
        <boxGeometry args={size} />
        <meshStandardMaterial color={color} roughness={0.85} emissive={emissive ? color : "#000"} emissiveIntensity={emissive} />
      </mesh>
      {status && (
        <mesh position={[0, size[1] / 2 + 0.012, 0]}>
          <boxGeometry args={[size[0] + 0.002, 0.024, size[2] + 0.002]} />
          <meshStandardMaterial color={status} emissive={status} emissiveIntensity={0.35} />
        </mesh>
      )}
    </group>
  );
}

function Walls({ design, assessment }: { design: RoomDesign; assessment?: RoomAssessment }) {
  const { width_m: W, length_m: L } = design.room;
  const H = Math.min(CUT, design.room.height_m);
  const parts: React.ReactNode[] = [];

  const tkOf = (id: WallId) => {
    const w = design.walls.find((x) => x.id === id)!;
    return Math.max(wallThicknessMm(w) / 1000, 0.06);
  };

  for (const w of design.walls) {
    const tk = tkOf(w.id);
    const rows = assessment?.paths.filter((p) => p.wall === w.id) ?? [];
    const wallSt: PathResult | undefined = rows.find((p) => p.kind === "wall");
    const opSt = rows.filter((p) => p.kind !== "wall");
    const wallColor = wallThicknessMm(w) > 0 ? MATERIAL_COLORS[w.material1] ?? "#e4ebf1" : "#f4f6f8";
    const status = wallSt ? STATUS_COLOR[wallSt.status] : undefined;
    const span = wallSpan(design, w.id);
    const horiz = w.id === "N" || w.id === "S";

    // centre of a stretch [a, b] along this wall, at height y with height h, and its box size
    const box = (a: number, b: number, y: number, h: number, depth = tk): { at: [number, number, number]; size: [number, number, number] } => {
      const mid = (a + b) / 2, len = b - a;
      const [px, pz] =
        w.id === "N" ? toScene(design, mid, L + tk / 2)
        : w.id === "S" ? toScene(design, mid, -tk / 2)
        : w.id === "E" ? toScene(design, W + tk / 2, mid)
        : toScene(design, -tk / 2, mid);
      return { at: [px, y, pz], size: horiz ? [len, h, depth] : [depth, h, len] };
    };

    const ops = w.openings.map((o, i) => ({ o, i, a: o.center_along_wall_m - o.width_m / 2, b: o.center_along_wall_m + o.width_m / 2 }))
      .sort((p, q) => p.a - q.a);
    let cursor = 0;
    for (const { o, i, a, b } of ops) {
      if (a > cursor + 1e-3) {
        const bx = box(cursor, a, H / 2, H);
        parts.push(<Block key={`${w.id}s${i}`} {...bx} color={wallColor} status={status} />);
      }
      const st = opSt[i] ? STATUS_COLOR[opSt[i].status] : "#829ab1";
      if (o.kind === "door") {
        const bx = box(a, b, H / 2, H, Math.min(0.06, tk));
        parts.push(<Block key={`${w.id}d${i}`} {...bx} color={st} emissive={0.25} />);
      } else if (o.kind === "window") {
        const sill = box(a, b, WIN_SILL / 2, WIN_SILL);
        parts.push(<Block key={`${w.id}w${i}a`} {...sill} color={wallColor} status={undefined} />);
        const glass = box(a, b, WIN_SILL + (H - WIN_SILL) / 2, H - WIN_SILL, Math.min(0.04, tk));
        parts.push(
          <mesh key={`${w.id}w${i}b`} position={glass.at}>
            <boxGeometry args={glass.size} />
            <meshStandardMaterial color={st} transparent opacity={0.5} emissive={st} emissiveIntensity={0.3} />
          </mesh>,
        );
      } else {
        const full = box(a, b, H / 2, H);
        parts.push(<Block key={`${w.id}u${i}`} {...full} color={wallColor} status={status} />);
        const duct = box(o.center_along_wall_m - 0.12, o.center_along_wall_m + 0.12, Math.min(1.1, H - 0.2), 0.24, tk + 0.06);
        parts.push(<Block key={`${w.id}v${i}`} {...duct} color={st} emissive={0.3} />);
      }
      cursor = Math.max(cursor, b);
    }
    if (span > cursor + 1e-3) {
      const bx = box(cursor, span, H / 2, H);
      parts.push(<Block key={`${w.id}end`} {...bx} color={wallColor} status={status} />);
    }
  }

  // corner posts
  const corners: [WallId, WallId, number, number][] = [["S", "W", 0, 0], ["S", "E", W, 0], ["N", "E", W, L], ["N", "W", 0, L]];
  for (const [ns, ew, x, y] of corners) {
    const tns = tkOf(ns), tew = tkOf(ew);
    const cx = x === 0 ? -tew / 2 : W + tew / 2;
    const cy = y === 0 ? -tns / 2 : L + tns / 2;
    const [px, pz] = toScene(design, cx, cy);
    parts.push(<Block key={`c${ns}${ew}`} at={[px, H / 2, pz]} size={[tew, H, tns]} color="#d9e2ec" />);
  }
  return <>{parts}</>;
}

function Rings({ at }: { at: [number, number, number] }) {
  const group = useRef<THREE.Group>(null);
  useFrame(({ clock }) => {
    const g = group.current;
    if (!g) return;
    g.children.forEach((m, i) => {
      const p = (clock.elapsedTime * 0.35 + i / g.children.length) % 1;
      m.scale.setScalar(0.2 + p * 2.4);
      ((m as THREE.Mesh).material as THREE.MeshBasicMaterial).opacity = 0.5 * (1 - p);
    });
  });
  return (
    <group ref={group} position={at}>
      {[0, 1, 2].map((i) => (
        <mesh key={i} rotation={[-Math.PI / 2, 0, 0]}>
          <ringGeometry args={[0.96, 1, 64]} />
          <meshBasicMaterial color="#f2c94c" transparent depthWrite={false} side={THREE.DoubleSide} />
        </mesh>
      ))}
    </group>
  );
}

function Source({ design }: { design: RoomDesign }) {
  const core = useRef<THREE.Mesh>(null);
  useFrame(({ clock }) => {
    if (core.current) core.current.scale.setScalar(1 + Math.sin(clock.elapsedTime * 2.4) * 0.08);
  });
  const [x, z] = toScene(design, design.source.x_m, design.source.y_m);
  return (
    <group position={[x, 0, z]}>
      <RoundedBox args={[0.7, 0.45, 0.6]} radius={0.06} position={[0, 0.23, 0]} castShadow>
        <meshStandardMaterial color="#d9e2ec" roughness={0.6} />
      </RoundedBox>
      <mesh ref={core} position={[0, 0.95, 0]}>
        <sphereGeometry args={[0.14, 32, 32]} />
        <meshStandardMaterial color="#ffffff" emissive="#f2c94c" emissiveIntensity={2.2} />
      </mesh>
      <pointLight position={[0, 1, 0]} color="#f7dc7c" intensity={3} distance={4} />
      <Rings at={[0, 0.95, 0]} />
    </group>
  );
}

function Chip({ position, children, color }: { position: [number, number, number]; children: React.ReactNode; color: string }) {
  const narrow = useThree((s) => s.size.width < 520);
  return (
    <Html position={position} center distanceFactor={narrow ? 7 : 10} zIndexRange={[10, 0]}>
      <div className="pointer-events-none whitespace-nowrap rounded-full px-2.5 py-1 text-[11px] font-semibold text-white shadow-lg" style={{ background: color }}>
        {children}
      </div>
    </Html>
  );
}

function Rig({ design }: { design: RoomDesign }) {
  const { camera, size } = useThree();
  const span = Math.max(design.room.width_m, design.room.length_m);
  useEffect(() => {
    const a = size.width / size.height;
    const k = (a < 0.9 ? 1.35 : a < 1.15 ? 1.18 : 1.0) * (span / 4 + 0.2);
    camera.position.set(4.6 * k, 5.0 * k, 5.8 * k);
    camera.lookAt(0, 0.3, 0);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [camera, size.width, size.height, Math.round(span * 2)]);
  return null;
}

function Scene({ design, assessment, field, labels }: { design: RoomDesign; assessment?: RoomAssessment; field?: FieldGrid; labels: Labels }) {
  const tex = useFloor(field);
  const { width_m: W, length_m: L } = design.room;
  const H = Math.min(CUT, design.room.height_m);
  const chips = design.walls.map((w) => {
    const st = assessment?.paths.find((p) => p.wall === w.id && p.kind === "wall");
    const tk = Math.max(wallThicknessMm(w) / 1000, 0.06);
    const [x, z] =
      w.id === "N" ? toScene(design, W / 2, L + tk + 0.15)
      : w.id === "S" ? toScene(design, W / 2, -tk - 0.15)
      : w.id === "E" ? toScene(design, W + tk + 0.15, L / 2)
      : toScene(design, -tk - 0.15, L / 2);
    return { id: w.id, x, z, color: st ? STATUS_COLOR[st.status] : "#52667a", text: `${labels.wall(w.id)}${st ? ` · ${labels.status(st.status)}` : ""}` };
  });
  return (
    <>
      <color attach="background" args={["#0a1b2b"]} />
      <ambientLight intensity={0.8} />
      <directionalLight position={[4, 8, 3]} intensity={1.35} castShadow shadow-mapSize={[1024, 1024]} />
      {tex && field && (
        <mesh rotation={[-Math.PI / 2, 0, 0]} position={[(field.minX + field.maxX) / 2 - W / 2, -0.001, -((field.minY + field.maxY) / 2 - L / 2)]} receiveShadow>
          <planeGeometry args={[field.maxX - field.minX, field.maxY - field.minY]} />
          <meshStandardMaterial map={tex} roughness={1} transparent depthWrite={false} />
        </mesh>
      )}
      <Walls design={design} assessment={assessment} />
      <Source design={design} />
      {/* drei Html drops the first portal it mounts under React 19; this one absorbs that. */}
      <Html position={[0, -20, 0]}><span /></Html>
      {chips.map((c) => (
        <Chip key={c.id} position={[c.x, H + 0.35, c.z]} color={c.color}>{c.text}</Chip>
      ))}
      <Rig design={design} />
      <OrbitControls enablePan={false} enableDamping minDistance={3} maxDistance={30} minPolarAngle={0.25} maxPolarAngle={1.35} target={[0, 0.3, 0]} />
    </>
  );
}

export default function RoomScene(props: { design: RoomDesign; assessment?: RoomAssessment; field?: FieldGrid; labels: Labels }) {
  return (
    <Canvas shadows dpr={[1, 2]} camera={{ position: [6, 6, 7], fov: 38 }} gl={{ antialias: true, preserveDrawingBuffer: true }}>
      <Scene {...props} />
    </Canvas>
  );
}
