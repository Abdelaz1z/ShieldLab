// Packs the unmodified Python physics engine for the browser (Pyodide) and
// copies the Pyodide runtime next to it, so the site needs no backend or CDN.
import { readFileSync, writeFileSync, mkdirSync, readdirSync, statSync, copyFileSync } from "node:fs";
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
// The Room Designer's analytical tier. The surrogate / Monte Carlo modules need numpy, sklearn
// and trained models, so they stay out of the browser build.
for (const f of ["__init__", "model", "geometry", "engines", "merge_rule", "transport_materials", "decision_support", "cost"]) {
  add(join(pkg, "room", `${f}.py`), `shieldlab/room/${f}.py`);
}
add(join(repo, "ui", "modality_config.py"), "modality_config.py");
add(join(web, "engine", "shieldlab_web.py"), "shieldlab_web.py");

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
console.log(`engine: ${Object.keys(files).length} files, ${(zip.length / 1024).toFixed(0)} KB -> ${relative(web, out)}`);
