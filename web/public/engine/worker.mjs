// Runs the ShieldLab Python engine (unmodified) inside Pyodide, off the main thread.
import { loadPyodide } from "/pyodide/pyodide.mjs";

let pyodide = null;
let mod = null;
let api = null;

async function boot() {
  pyodide = await loadPyodide({ indexURL: "/pyodide/" });
  const zip = await (await fetch("/engine/shieldlab.zip")).arrayBuffer();
  pyodide.unpackArchive(zip, "zip", { extractDir: "/home/pyodide/sl" });
  pyodide.runPython("import sys; sys.path.insert(0, '/home/pyodide/sl')");
  mod = pyodide.pyimport("shieldlab_web");
  api = {
    catalog: () => mod.catalog(),
    assess: (p) => mod.assess(p),
    room_catalog: () => mod.room_catalog(),
    room_assess: (p) => mod.room_assess(p),
    field_run: fieldRun,
  };
}

// ---- dose-field simulation: numpy and the U-Net load only when first asked for.
let field = null;

function fieldInit(progress) {
  if (!field) {
    field = (async () => {
      const cfg = await (await fetch("/engine/field.json")).json();
      if (!cfg.numpy) throw new Error("The dose-field simulation is not available in this build.");
      progress({ stage: "numpy" });
      await pyodide.loadPackage(cfg.numpy);
      progress({ stage: "model" });
      const ort = await import("/ort/ort.wasm.min.mjs");
      ort.env.wasm.wasmPaths = "/ort/";
      ort.env.wasm.numThreads = self.crossOriginIsolated ? Math.max(1, Math.min(4, navigator.hardwareConcurrency || 1)) : 1;
      const session = await ort.InferenceSession.create(cfg.model);
      return { ort, session };
    })();
    field.catch(() => { field = null; });
  }
  return field;
}

async function fieldRun(arg, progress) {
  const { ort, session } = await fieldInit(progress);
  for (let i = 0; i < 8; i++) {
    const out = mod.field_step(arg);
    const step = JSON.parse(out);
    if (!step.need) return out;
    progress({ stage: "pass", done: step.done });
    const x = mod.field_input();
    const buf = x.getBuffer("f32");
    const data = buf.data.slice();
    const shape = [1, ...buf.shape];
    buf.release();
    x.destroy();
    const r = await session.run({ input: new ort.Tensor("float32", data, shape) });
    mod.field_put(step.need, r.logdose.data);
  }
  throw new Error("The dose-field simulation did not converge.");
}

const ready = boot().then(
  () => self.postMessage({ type: "ready" }),
  (err) => self.postMessage({ type: "fatal", error: String(err) }),
);

self.onmessage = async ({ data }) => {
  await ready;
  const { id, fn, arg } = data;
  try {
    const out = await api[fn](arg, (progress) => self.postMessage({ id, progress }));
    self.postMessage({ id, ok: true, result: JSON.parse(out) });
  } catch (err) {
    self.postMessage({ id, ok: false, error: String(err) });
  }
};
