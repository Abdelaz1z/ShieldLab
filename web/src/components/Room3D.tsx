"use client";

import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { Html, OrbitControls, RoundedBox } from "@react-three/drei";
import { useEffect, useMemo, useRef } from "react";
import * as THREE from "three";

// Representative PET uptake room (same example as the app): 4.0 x 3.5 m, F-18 at the centre.
const W = 4.0;
const D = 3.5;
const H = 1.25; // cut-away wall height so the inside stays visible
const T = 0.2;

export const STATUS = { pass: "#0b7285", review: "#e09a1a", fail: "#d9443b" } as const;
type Status = keyof typeof STATUS;

// Transmission factor used only for the illustrative floor field.
const LEAK = { pass: 0.03, review: 0.1, fail: 0.55 };

function inRange(v: number, a: number, b: number) {
  return v >= a && v <= b;
}

/** Floor dose field: inverse square from the source, attenuated by the wall it crossed. */
function useDoseTexture() {
  return useMemo(() => {
    const size = 256;
    const ext = 7; // metres covered by the texture
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = size;
    const ctx = canvas.getContext("2d")!;
    const img = ctx.createImageData(size, size);
    const ramp = [
      [10, 27, 43],
      [16, 58, 87],
      [11, 114, 133],
      [155, 216, 222],
      [255, 244, 214],
    ];
    const color = (v: number) => {
      const x = Math.max(0, Math.min(0.999, v)) * (ramp.length - 1);
      const i = Math.floor(x);
      const f = x - i;
      return ramp[i].map((c, k) => c + (ramp[i + 1][k] - c) * f);
    };
    for (let py = 0; py < size; py++) {
      for (let px = 0; px < size; px++) {
        const x = (px / size - 0.5) * ext;
        const z = (py / size - 0.5) * ext;
        const r2 = x * x + z * z + 0.08;
        let dose = 1 / r2;
        const outX = Math.abs(x) > W / 2;
        const outZ = Math.abs(z) > D / 2;
        if (outX || outZ) {
          // which wall does the ray from the centre cross first?
          const tx = outX ? W / 2 / Math.abs(x) : Infinity;
          const tz = outZ ? D / 2 / Math.abs(z) : Infinity;
          let status: Status = "pass";
          if (tx < tz) {
            const zc = z * tx;
            if (x > 0) status = inRange(zc, -0.1, 0.8) ? "fail" : inRange(zc, -1.2, -0.7) ? "review" : "review";
          } else if (z < 0) {
            const xc = x * tz;
            status = inRange(xc, -1.0, 0.2) ? "fail" : "pass";
          }
          dose *= LEAK[status];
        }
        const v = Math.log10(dose * 60) / 2.5;
        const [r, g, b] = color(v);
        const o = (py * size + px) * 4;
        img.data[o] = r;
        img.data[o + 1] = g;
        img.data[o + 2] = b;
        // fade the square edge of the floor into the background
        const rr = Math.sqrt(x * x + z * z);
        img.data[o + 3] = 255 * Math.max(0, Math.min(1, (ext / 2 - rr) / 0.7));
      }
    }
    ctx.putImageData(img, 0, 0);
    const tex = new THREE.CanvasTexture(canvas);
    tex.colorSpace = THREE.SRGBColorSpace;
    return { tex, ext };
  }, []);
}

function Wall({ from, to, status = "pass" }: { from: [number, number]; to: [number, number]; status?: Status }) {
  const dx = to[0] - from[0];
  const dz = to[1] - from[1];
  const len = Math.hypot(dx, dz);
  const angle = Math.atan2(dz, dx);
  return (
    <group position={[(from[0] + to[0]) / 2, 0, (from[1] + to[1]) / 2]} rotation={[0, -angle, 0]}>
      <mesh position={[0, H / 2, 0]} castShadow receiveShadow>
        <boxGeometry args={[len, H, T]} />
        <meshStandardMaterial color="#eef3f6" roughness={0.85} />
      </mesh>
      <mesh position={[0, H + 0.012, 0]}>
        <boxGeometry args={[len, 0.024, T + 0.002]} />
        <meshStandardMaterial color={STATUS[status]} emissive={STATUS[status]} emissiveIntensity={0.25} />
      </mesh>
    </group>
  );
}

function Rings() {
  const group = useRef<THREE.Group>(null);
  useFrame(({ clock }) => {
    const g = group.current;
    if (!g) return;
    g.children.forEach((m, i) => {
      const p = (clock.elapsedTime * 0.35 + i / g.children.length) % 1;
      m.scale.setScalar(0.2 + p * 2.6);
      ((m as THREE.Mesh).material as THREE.MeshBasicMaterial).opacity = 0.55 * (1 - p);
    });
  });
  return (
    <group ref={group} position={[0, 0.9, 0]}>
      {[0, 1, 2].map((i) => (
        <mesh key={i} rotation={[-Math.PI / 2, 0, 0]}>
          <ringGeometry args={[0.96, 1, 64]} />
          <meshBasicMaterial color="#9bd8de" transparent depthWrite={false} side={THREE.DoubleSide} />
        </mesh>
      ))}
    </group>
  );
}

function Source() {
  const core = useRef<THREE.Mesh>(null);
  useFrame(({ clock }) => {
    if (core.current) core.current.scale.setScalar(1 + Math.sin(clock.elapsedTime * 2.4) * 0.08);
  });
  return (
    <group>
      {/* uptake chair / bed */}
      <RoundedBox args={[1.5, 0.45, 0.7]} radius={0.08} position={[0, 0.25, 0]} castShadow>
        <meshStandardMaterial color="#d9e2ec" roughness={0.6} />
      </RoundedBox>
      <mesh ref={core} position={[0, 0.9, 0]}>
        <sphereGeometry args={[0.16, 32, 32]} />
        <meshStandardMaterial color="#ffffff" emissive="#9bd8de" emissiveIntensity={2.2} />
      </mesh>
      <pointLight position={[0, 0.95, 0]} color="#9bd8de" intensity={4} distance={4} />
      <Rings />
    </group>
  );
}

function Chip({ position, label, status }: { position: [number, number, number]; label: string; status: Status }) {
  const narrow = useThree((s) => s.size.width < 520);
  return (
    <Html position={position} center distanceFactor={narrow ? 6.5 : 10} zIndexRange={[10, 0]}>
      <div
        className="pointer-events-none whitespace-nowrap rounded-full px-2.5 py-1 text-[11px] font-semibold text-white shadow-lg"
        style={{ background: STATUS[status] }}
      >
        {label}
      </div>
    </Html>
  );
}

/** Frame the room for the canvas shape: phones get a wider shot. */
function Rig() {
  const { camera, size } = useThree();
  useEffect(() => {
    const a = size.width / size.height;
    const k = a < 0.9 ? 1.32 : a < 1.15 ? 1.18 : 1.02;
    camera.position.set(5.2 * k, 4.6 * k, 5.6 * k);
    camera.lookAt(0, 0.4, 0);
  }, [camera, size]);
  return null;
}

function Scene({ labels }: { labels: Record<string, string> }) {
  const { tex, ext } = useDoseTexture();
  const x = W / 2;
  const z = D / 2;
  return (
    <>
      <ambientLight intensity={0.75} />
      <directionalLight position={[4, 7, 3]} intensity={1.4} castShadow shadow-mapSize={[1024, 1024]} />
      <mesh rotation={[-Math.PI / 2, 0, 0]} receiveShadow>
        <planeGeometry args={[ext, ext]} />
        <meshStandardMaterial map={tex} roughness={1} transparent depthWrite={false} />
      </mesh>

      {/* North wall with the failing lead-glass window */}
      <Wall from={[-x, -z]} to={[-1.0, -z]} />
      <Wall from={[0.2, -z]} to={[x, -z]} />
      <mesh position={[-0.4, 0.25, -z]}>
        <boxGeometry args={[1.2, 0.5, T]} />
        <meshStandardMaterial color="#eef3f6" />
      </mesh>
      <mesh position={[-0.4, 0.85, -z]}>
        <boxGeometry args={[1.2, 0.7, 0.06]} />
        <meshStandardMaterial color={STATUS.fail} transparent opacity={0.55} emissive={STATUS.fail} emissiveIntensity={0.3} />
      </mesh>

      {/* East wall: failing door and a duct flagged for review */}
      <Wall from={[x, -z]} to={[x, -0.1]} status="review" />
      <Wall from={[x, 0.8]} to={[x, z]} status="review" />
      <mesh position={[x + 0.02, H / 2, 0.35]}>
        <boxGeometry args={[0.07, H, 0.9]} />
        <meshStandardMaterial color={STATUS.fail} emissive={STATUS.fail} emissiveIntensity={0.25} />
      </mesh>
      <mesh position={[x, 1.0, -0.95]}>
        <boxGeometry args={[T + 0.08, 0.22, 0.4]} />
        <meshStandardMaterial color={STATUS.review} emissive={STATUS.review} emissiveIntensity={0.3} />
      </mesh>

      <Wall from={[x, z]} to={[-x, z]} />
      <Wall from={[-x, z]} to={[-x, -z]} />

      <Source />

      {/* drei Html drops the first portal it mounts under React 19; this one absorbs that. */}
      <Html position={[0, -20, 0]}><span /></Html>
      <Chip position={[x + 0.35, 1.5, 0.75]} label={labels.door} status="fail" />
      <Chip position={[x + 0.2, 2.05, -1.25]} label={labels.duct} status="review" />
      <Chip position={[-0.4, 1.75, -z]} label={labels.window} status="fail" />
      <Rig />

      <OrbitControls
        enableZoom={false}
        enablePan={false}
        autoRotate
        autoRotateSpeed={0.6}
        minPolarAngle={0.5}
        maxPolarAngle={1.25}
      />
    </>
  );
}

export default function Room3D({ labels }: { labels: Record<string, string> }) {
  return (
    <Canvas shadows dpr={[1, 2]} camera={{ position: [5.2, 4.6, 5.6], fov: 38 }} gl={{ antialias: true }}>
      <Scene labels={labels} />
    </Canvas>
  );
}
