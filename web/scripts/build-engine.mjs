// Packs the unmodified Python physics engine for the browser (Pyodide) and
// copies the Pyodide runtime next to it, so the site needs no backend or CDN.
import { readFileSync, writeFileSync, mkdirSync, readdirSync, statSync, copyFileSync, existsSync } from "node:fs";
import { createHash } from "node:crypto";
import { join, dirname, relative } from "node:path";
import { fileURLToPath } from "node:url";
import { zipSync } from "fflate";

const web = join(dirname(fileURLToPath(import.meta.url)), "..");
const repo = join(web, "..");
const files = {};

function add(abs, as) {
  files[as] = readFileSync(abs);
}
function addTree(dir, prefix, keep) {
  for (const name of readdirSync(dir)) {
    const abs = join(dir, name);
    if (statSync(abs).isDirectory()) {
      if (name !== "__pycache__") addTree(abs, `${prefix}/${name}`, keep);
    } else if (keep(name)) {
      add(abs, `${prefix}/${name}`);
    }
  }
}

const pkg = join(repo, "shieldlab");
add(join(pkg, "__init__.py"), "shieldlab/__init__.py");
add(join(pkg, "data_loader.py"), "shieldlab/data_loader.py");
// slab_mc.py is the offline Monte Carlo validator (numpy); the browser path never imports it.
addTree(join(pkg, "physics"), "shieldlab/physics", (n) => n.endsWith(".py") && n !== "slab_mc.py");
addTree(join(pkg, "regulatory"), "shieldlab/regulatory", (n) => n.endsWith(".py"));
addTree(join(pkg, "data"), "shieldlab/data", (n) => n.endsWith(".json"));
// The Room Designer's analytical tier, and the dose-field U-Net tier (field_surrogate, numpy,
// loaded on demand). The Monte Carlo transport (numba) and the sklearn surrogates stay out.
for (const f of ["__init__", "model", "geometry", "engines", "merge_rule", "transport_materials", "decision_support", "cost",
  "field_surrogate", "oblique_correction", "surrogate_e", "surrogate_guard"]) {
  add(join(pkg, "room", `${f}.py`), `shieldlab/room/${f}.py`);
}
add(join(repo, "ui", "modality_config.py"), "modality_config.py");
add(join(web, "engine", "shieldlab_web.py"), "shieldlab_web.py");
add(join(repo, "models", "field_unet", "norm.json"), "field_norm.json");

// Printed on every report: identifies the engine sources and data that produced it.
const digest = createHash("sha256");
for (const name of Object.keys(files).sort()) digest.update(name).update("\0").update(files[name]);
files["engine_build.txt"] = Buffer.from(digest.digest("hex").slice(0, 10));

const out = join(web, "public", "engine");
mkdirSync(out, { recursive: true });
const zip = zipSync(files, { level: 9 });
writeFileSync(join(out, "shieldlab.zip"), zip);

const py = join(web, "node_modules", "pyodide");
const pyOut = join(web, "public", "pyodide");
mkdirSync(pyOut, { recursive: true });
for (const f of ["pyodide.js", "pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json"]) {
  copyFileSync(join(py, f), join(pyOut, f));
}
// ---- dose-field simulation: the U-Net (ONNX), onnxruntime-web, and Pyodide's numpy wheel
copyFileSync(join(repo, "models", "field_unet", "field_unet.onnx"), join(out, "field_unet.onnx"));
const ortIn = join(web, "node_modules", "onnxruntime-web", "dist");
const ortOut = join(web, "public", "ort");
mkdirSync(ortOut, { recursive: true });
for (const f of ["ort.wasm.min.mjs", "ort-wasm-simd-threaded.mjs", "ort-wasm-simd-threaded.wasm"]) {
  copyFileSync(join(ortIn, f), join(ortOut, f));
}
const sha256 = (buf) => createHash("sha256").update(buf).digest("hex");
async function numpyWheel() {
  const lock = JSON.parse(readFileSync(join(pyOut, "pyodide-lock.json"), "utf8")).packages.numpy;
  const dest = join(pyOut, lock.file_name);
  if (existsSync(dest) && sha256(readFileSync(dest)) === lock.sha256) return lock.file_name;
  const version = JSON.parse(readFileSync(join(py, "package.json"), "utf8")).version;
  try {
    const res = await fetch(`https://cdn.jsdelivr.net/pyodide/v${version}/full/${lock.file_name}`);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const buf = Buffer.from(await res.arrayBuffer());
    if (sha256(buf) !== lock.sha256) throw new Error("checksum mismatch");
    writeFileSync(dest, buf);
    return lock.file_name;
  } catch (err) {
    // Offline builds may point at a compatible wheel on disk instead.
    const local = process.env.SHIELDLAB_NUMPY_WHEEL;
    if (local && existsSync(local)) {
      const name = local.split("/").pop();
      copyFileSync(local, join(pyOut, name));
      return name;
    }
    console.warn(`engine: numpy wheel unavailable (${err.message}); the dose-field simulation is disabled`);
    return null;
  }
}
const wheel = await numpyWheel();
writeFileSync(join(out, "field.json"), JSON.stringify(wheel ? { numpy: `/pyodide/${wheel}`, model: "/engine/field_unet.onnx" } : { numpy: null }));

console.log(`engine: ${Object.keys(files).length} files, ${(zip.length / 1024).toFixed(0)} KB -> ${relative(web, out)}`);
