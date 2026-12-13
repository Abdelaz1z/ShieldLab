// Runs the ShieldLab Python engine (unmodified) inside Pyodide, off the main thread.
import { loadPyodide } from "/pyodide/pyodide.mjs";

let api = null;

async function boot() {
  const pyodide = await loadPyodide({ indexURL: "/pyodide/" });
  const zip = await (await fetch("/engine/shieldlab.zip")).arrayBuffer();
  pyodide.unpackArchive(zip, "zip", { extractDir: "/home/pyodide/sl" });
  pyodide.runPython("import sys; sys.path.insert(0, '/home/pyodide/sl')");
  const mod = pyodide.pyimport("shieldlab_web");
  api = {
    catalog: () => mod.catalog(),
    assess: (p) => mod.assess(p),
    room_catalog: () => mod.room_catalog(),
    room_assess: (p) => mod.room_assess(p),
  };
}

const ready = boot().then(
  () => self.postMessage({ type: "ready" }),
  (err) => self.postMessage({ type: "fatal", error: String(err) }),
);

self.onmessage = async ({ data }) => {
  await ready;
  const { id, fn, arg } = data;
  try {
    const out = api[fn](arg);
    self.postMessage({ id, ok: true, result: JSON.parse(out) });
  } catch (err) {
    self.postMessage({ id, ok: false, error: String(err) });
  }
};
