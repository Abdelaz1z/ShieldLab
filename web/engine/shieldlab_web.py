"""Browser bridge: the web app calls these functions through Pyodide.

Everything takes and returns JSON strings, so the JavaScript side never touches
Python objects. The physics is the unmodified `shieldlab` package.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

from shieldlab import data_loader as dl
from shieldlab.physics import barriers as ba
from shieldlab.physics import beams as bm
from shieldlab.physics import optimize, solver
from shieldlab.physics import sources as src
from shieldlab.regulatory import limits as reg

import modality_config as mc

SCATTER_ANGLES = [10, 20, 30, 45, 60, 90, 135, 150]
CT_KVP = [80, 100, 120, 140]
FRAMEWORKS = {"NCRP": "NCRP Weekly Design Goals", "IAEA_NRRC": "IAEA GSR Part 3 / Saudi NRRC"}


def _clean(value):
    """Make a value JSON-safe (no inf/nan, dataclasses already flattened)."""
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_clean(v) for v in value]
    return value


def _references(keys) -> list:
    """Full citations, in order, for the report's reference list."""
    return [{"key": k, "text": dl.citation(k)} for k in dict.fromkeys(keys)]


def _build() -> str:
    """Hash of the packed engine sources and data (web/scripts/build-engine.mjs), so a report
    can be traced to the exact engine that produced it."""
    try:
        return (Path(__file__).with_name("engine_build.txt")).read_text().strip()
    except OSError:
        return "dev"


def catalog() -> str:
    mats = dl.materials()["materials"]
    ct_defaults = dl.scatter()["ct"]["dlp_defaults_mGy_cm"]
    data = {
        "groups": mc.groups(),
        "modalities": [dict(cfg, key=key) for key, cfg in mc.MODALITIES.items()],
        "kvp_options": mc.KVP_OPTIONS,
        "mv_options": mc.MV_OPTIONS,
        "ct_kvp_options": CT_KVP,
        "scatter_angles": SCATTER_ANGLES,
        "ct_dlp_defaults": {k: v.get("DLP") for k, v in ct_defaults.items() if isinstance(v, dict)},
        "frameworks": FRAMEWORKS,
        "occupancy": dl.limits()["occupancy_factors"]["table"],
        "materials": {k: {"density": v.get("density_kg_m3"), "name": v.get("label", k)}
                      for k, v in mats.items()},
        "increments": {k: solver.thickness_increment(k) for k in mats},
    }
    return json.dumps(_clean(data))


def _source(p: dict):
    cfg = mc.MODALITIES[p["modality"]]
    builder = cfg["builder"]
    i = p.get("inputs", {})
    if builder == "diagnostic":
        return src.diagnostic_source(
            cfg["distribution"], float(i["patients"]), float(i["d_primary"]),
            float(i["d_secondary"]), kvp=int(i["kvp"]),
            include_primary=bool(i.get("include_primary", True)),
            secondary_geometry=i.get("geometry", "leak_forward_back"))
    if builder == "ct":
        workloads = [src.CTExamWorkload(e["exam"], float(e["dlp"]), float(e["exams"]))
                     for e in i["exams"]]
        if not workloads:
            raise ValueError("Select at least one CT examination.")
        return src.ct_source(workloads, float(i["distance"]), int(i["kvp"]))
    if builder == "linac":
        term = src.linac_source(
            float(i["workload"]), i["energy"], float(i["d_primary"]), float(i["d_secondary"]),
            U_primary=float(i["use_factor"]), imrt_factor=float(i["imrt"]),
            scatter_angle_deg=float(i["scatter_angle"]))
        if i.get("barrier_type") == "secondary":
            term.components = [c for c in term.components if c.name != "primary"]
        return term
    # radionuclide and I-131 rooms are point sources
    return src.radionuclide_point_source(
        cfg["nuclide"], float(i["activity"]), float(i["distance"]),
        hours_per_week=float(i["hours"]))


def assess(payload: str) -> str:
    try:
        return json.dumps(_clean(_assess(json.loads(payload))))
    except (ValueError, KeyError, TypeError, ZeroDivisionError) as exc:
        return json.dumps({"error": str(exc)})


def _assess(p: dict) -> dict:
    source = _source(p)
    beams = [c.beam for c in source.components]
    available = bm.available_materials_for(beams) or list(dl.materials()["materials"])
    narrow = set(bm.narrow_beam_materials_for(beams))
    kernel = set(bm.point_kernel_materials_for(beams))

    barrier, skipped = ba.Barrier(), []
    for layer in p.get("layers", []):
        if layer["material"] in available:
            barrier.add(layer["material"], max(0.0, float(layer["thickness"])))
        else:
            skipped.append(layer["material"])

    goal = reg.design_goal(p["framework"], p["area_type"],
                           occupancy_T=float(p["occupancy"]),
                           override_P_weekly=p.get("custom_goal"))
    ev = solver.evaluate(source, barrier, goal)
    v = ev.verdict
    options = optimize.rank_options(source, goal)
    return {
        "unit": source.unit,
        "source": [{"name": c.name, "unshielded": c.unshielded, "detail": c.detail}
                   for c in source.components],
        "materials": [{"key": m, "narrow_beam": m in narrow, "point_kernel": m in kernel}
                      for m in available],
        "goal": {"P_weekly": goal.P_weekly, "unit": goal.unit, "basis": goal.basis,
                 "occupancy": goal.occupancy_T},
        "result": {
            "status": v.status,
            "message": v.message,
            "transmitted": v.transmitted,
            "goal_over_T": v.goal_over_T,
            "margin": v.margin_ratio,
            "review_reasons": v.review_reasons,
            "transmitted_secondary": ev.transmitted_secondary,
            "barrier": barrier.describe(),
            "layers": [{"material": x.material, "thickness": x.thickness_mm}
                       for x in barrier.layers if x.thickness_mm > 0],
            "skipped": skipped,
            # Some workload distributions have no primary kerma in NCRP 147, and the engine then
            # returns scatter and leakage only. Say so when the user asked for the primary beam.
            "primary_missing": (mc.MODALITIES[p["modality"]]["builder"] == "diagnostic"
                                and bool(p["inputs"].get("include_primary", True))
                                and all(c.name != "primary" for c in source.components)),
            "merged": barrier.merge_adjacent().describe() if barrier.was_merged() else None,
            "areal_density": ev.areal_density_kg_m2,
            "equivalents": ev.equivalents,
            "components": [{"name": c.name, "unshielded": c.unshielded,
                            "transmission": c.transmission, "transmitted": c.transmitted,
                            "detail": c.detail}
                           for c in ev.components],
            "notes": ev.notes,
        },
        "options": [{
            "material": o.material, "label": o.label, "required_mm": o.required_mm,
            "preferred_mm": o.preferred_mm, "cost": o.cost_per_m2_usd,
            "cost_low": o.cost_low_usd, "cost_high": o.cost_high_usd,
            "weight": o.weight_per_m2_kg, "feasible": o.feasible,
            "already_met": o.already_met, "review": o.review_required,
            "narrow_beam": o.narrow_beam, "cheapest": o.is_cheapest,
            "lightest": o.is_lightest, "thinnest": o.is_thinnest, "note": o.note,
        } for o in options],
        "headline": optimize.headline(options),
        "profile": _profile(source, barrier),
        "references": _references([*source.refs, *goal.refs]),
        "build": _build(),
    }


def _profile(source, barrier, points: int = 40) -> list:
    """Transmitted dose versus depth through the stack, for the attenuation chart."""
    layers = [layer for layer in barrier.layers if layer.thickness_mm > 0]
    total = sum(layer.thickness_mm for layer in layers)
    if total <= 0:
        return []
    out = []
    for k in range(points + 1):
        depth = total * k / points
        partial, left = ba.Barrier(), depth
        for layer in layers:
            if left <= 0:
                break
            partial.add(layer.material, min(layer.thickness_mm, left))
            left -= layer.thickness_mm
        dose = sum(c.unshielded * partial.transmission(c.beam) for c in source.components)
        out.append([depth, dose])
    return out


# ---------------------------------------------------------------------------
# Room Designer: the unmodified `shieldlab.room` analytical engine.
# ---------------------------------------------------------------------------
def _room():
    """Import the room package. Its three-layer merge rule (surrogate tier only) imports numpy at
    module level; the analytical path never calls it, so a missing numpy is replaced by a module
    that raises on use instead of failing the import."""
    import sys
    import types
    try:
        import numpy  # noqa: F401
    except ImportError:
        stub = types.ModuleType("numpy")

        def _missing(name):
            raise ImportError(f"numpy.{name} is not available in the browser build")

        stub.__getattr__ = _missing
        stub._shieldlab_stub = True
        sys.modules["numpy"] = stub
    from shieldlab.room import cost, decision_support, engines, geometry, model
    return model, geometry, engines, decision_support, cost


def room_catalog() -> str:
    model, _g, engines, _d, _c = _room()
    mats = dl.materials()["materials"]
    data = {
        "isotopes": list(model.ISOTOPES),
        "wall_materials": {iso: engines.usable_wall_materials(iso) for iso in model.ISOTOPES},
        "occupancy": [{"label": k, "T": v} for k, v in model.OCCUPANCY_MENU.items()],
        "frameworks": FRAMEWORKS,
        "materials": {k: {"name": v.get("label", k)} for k, v in mats.items()},
        "default": json.loads(model.RoomDesign.default().to_json()),
    }
    return json.dumps(_clean(data))


def room_assess(payload: str) -> str:
    try:
        return json.dumps(_clean(_room_assess(json.loads(payload))))
    except Exception as exc:  # surfaced in the UI, never a silent wrong number
        return json.dumps({"error": f"{type(exc).__name__}: {exc}"})


def _row_status(r) -> str:
    """The Streamlit app's per-path status (ui/room_results.row_status_for), analytical tier."""
    if r.passes is False:
        return "fail"
    if r.passes is None or r.geometry_bias or (r.margin is not None and r.margin < 1.20):
        return "review"
    return "pass"


def _room_assess(p: dict) -> dict:
    model, geometry, engines, decision, cost = _room()
    mode = p.get("mode", "check")
    design = model.RoomDesign.from_json(json.dumps(p["design"]))
    errors = design.validate()
    if errors:
        return {"errors": errors}

    engine = engines.AnalyticalEngine(design)
    paths = geometry.all_paths(design)
    results = engine.evaluate_all(mode)
    summary = decision.summarize_results(results)
    rows = [_row_status(r) for r in results]
    status = ("FAIL" if summary["status"] == "FAIL"
              else "PASS" if summary["status"] == "PASS" and "review" not in rows else "REVIEW")

    s = design.source
    at_1m = src.radionuclide_point_source(
        nuclide=s.isotope, activity_mCi=s.activity_mCi(), d_m=1.0,
        hours_per_week=s.source_hours_per_week(), occupancy=1.0,
    )
    unit = at_1m.total_unshielded()
    goals = {w.id: engine._goal(w) for w in design.walls}

    out_paths = []
    for path, r, row in zip(paths, results, rows):
        out_paths.append({
            "wall": path.wall_id, "kind": path.kind, "label": path.label,
            "pop": list(path.pop_xy), "d_pop": path.d_pop_m,
            "status": row, "passes": r.passes, "dose": r.dose_mSv_wk, "goal_over_T": r.goal_over_T,
            "margin": r.margin, "B_required": r.B_required, "B": r.B_achieved,
            "suggested_mm": r.suggested_thickness_mm, "material": r.material, "note": r.note.strip(),
        })

    try:
        c = cost.room_costs(design, mode)
        costs = {
            "total_usd": c["total_current_usd"], "cheapest_usd": c["total_cheapest_usd"],
            "saving_usd": c["saving_usd"], "weight_kg": c["total_current_weight_kg"],
            "priced": c["priced_walls"], "walls": c["total_walls"],
            "by_wall": {w.wall_id: {"current": _option(w.current), "cheapest": _option(w.cheapest)}
                        for w in c["walls"]},
        }
    except Exception as exc:
        costs = {"error": str(exc)}

    critical = summary["critical"]
    return {
        "status": status,
        "message": summary["message"],
        "critical": critical.label if critical else None,
        "counts": {"evaluated": summary["evaluated_count"], "unknown": summary["unknown_count"],
                   "failed": summary["failed_count"]},
        "unshielded_1m": unit,
        "paths": out_paths,
        "costs": costs,
        "goals": {k: {"P_weekly": g.P_weekly, "unit": g.unit} for k, g in goals.items()},
        "source_detail": at_1m.components[0].detail,
        "references": _references([*at_1m.refs, *(r for g in goals.values() for r in g.refs)]),
        "build": _build(),
    }


def _option(o):
    if o is None:
        return None
    return {"material": o.material, "label": o.label, "mm": o.preferred_mm,
            "cost_m2": o.cost_per_m2_usd, "weight_m2": o.weight_per_m2_kg}


# ---------------------------------------------------------------- dose-field simulation (U-Net)
# The field tier is `shieldlab.room.field_surrogate`, unmodified. Only its network pass changes
# runtime: instead of onnxruntime in Python, each pass is handed to onnxruntime-web in the
# worker. `field_step` runs `FieldModel.predict`; when it needs a pass it has not got yet it
# stops, the worker reads that pass's input with `field_input`, runs the network, hands the
# output back with `field_put`, and calls `field_step` again. A design needs three passes.

_FIELD = {"passes": {}, "pending": None, "ready": False}


class _NeedPass(Exception):
    pass


def _field():
    """Import the field tier with real numpy (loaded by the worker before the first call)."""
    import importlib
    import sys
    if not _FIELD["ready"]:
        mod = sys.modules.get("numpy")
        if mod is not None and "_shieldlab_stub" in vars(mod):
            del sys.modules["numpy"]
            import numpy  # noqa: F401
            if "shieldlab.room.merge_rule" in sys.modules:
                importlib.reload(sys.modules["shieldlab.room.merge_rule"])
        import os
        from shieldlab.room import field_surrogate as fs
        here = os.path.dirname(os.path.abspath(__file__))
        path = os.path.join(here, "field_norm.json")  # in the browser zip
        if not os.path.exists(path):                    # a source checkout (tests)
            path = os.path.join(here, "..", "..", "models", "field_unet", "norm.json")
        with open(path) as fh:
            norm = json.load(fh)
        fs.FieldModel._MODEL, fs.FieldModel._NORM = "onnxruntime-web", norm
        fs.FieldModel._BACKEND, fs.FieldModel._TRIED = "onnx-web", True
        fs.FieldModel._log_dose = _log_dose_via_worker
        _FIELD["ready"] = True
    from shieldlab.room import field_surrogate as fs
    return fs


def _log_dose_via_worker(self, labels, energy_keV, source_mm):
    """FieldModel._log_dose with the network pass done by the worker (same input, same
    normalisation and de-normalisation as the ONNX branch of the original)."""
    import hashlib
    import numpy as np
    fs = _field()
    key = hashlib.sha1(labels.tobytes() + repr((float(energy_keV), tuple(source_mm))).encode()).hexdigest()
    nm = fs.FieldModel._NORM
    if key in _FIELD["passes"]:
        return _FIELD["passes"][key] * float(nm["y_std"]) + float(nm["y_mean"])
    X = fs._make_input(labels, energy_keV, source_mm)
    ch_mean = np.asarray(nm["ch_mean"], np.float32)[:, None, None, None]
    ch_std = np.asarray(nm["ch_std"], np.float32)[:, None, None, None]
    _FIELD["pending"] = (key, np.ascontiguousarray(((X - ch_mean) / ch_std).astype(np.float32)))
    raise _NeedPass(key)


def field_input():
    """The pending pass's network input, (1, 3, nz, ny, nx) float32, for the worker."""
    return _FIELD["pending"][1]


def field_put(key: str, output) -> None:
    """Store a network pass (normalised log dose, flat float32) the worker ran."""
    import numpy as np
    fs = _field()
    nx, ny, nz = fs.GRID
    _FIELD["passes"][key] = np.frombuffer(output.to_bytes(), dtype=np.float32).reshape(nz, ny, nx)
    _FIELD["pending"] = None


def field_step(payload: str) -> str:
    """Predict the field for a design: {"need": key} while a pass is missing, else the result."""
    try:
        p = json.loads(payload)
        fs = _field()
        model, *_ = _room()
        design = model.RoomDesign.from_json(json.dumps(p["design"]))
        try:
            pred = fs.FieldModel().predict(design)
        except _NeedPass as need:
            return json.dumps({"need": str(need), "done": len(_FIELD["passes"])})
        if len(_FIELD["passes"]) > 24:
            _FIELD["passes"].clear()
        return json.dumps(_clean(_field_result(fs, design, pred, float(p.get("unshielded_1m") or 0.0))))
    except Exception as exc:  # surfaced in the UI, never a silent wrong number
        return json.dumps({"error": f"{type(exc).__name__}: {exc}"})


def _field_result(fs, design, pred, u1m: float) -> dict:
    """The plan slice at source height, in mSv/week: the network's relative field scaled so its
    near-source in-room value matches the engine's unshielded dose at 1 m (inverse square)."""
    import numpy as np
    nx, ny, nz = fs.GRID
    vox = fs.VOXEL_MM / 1000.0
    iz, sy, sx = pred.source_vox
    sl = pred.log_dose[iz]
    xc, yc, _zc = fs._coord_axes()
    r = np.hypot(xc[None, :] - (sx - nx / 2.0 + 0.5) * fs.VOXEL_MM,
                 yc[:, None] - (sy - ny / 2.0 + 0.5) * fs.VOXEL_MM) / 1000.0
    x0, x1, y0, y1, _z0, _z1 = pred.bb["room"]
    inroom = np.zeros_like(sl, dtype=bool)
    inroom[y0:y1, x0:x1] = True
    ok = inroom & np.isfinite(sl)
    ref = None
    for lo, hi in ((0.4, 0.7), (0.3, 1.0), (0.2, 1.5)):
        sel = ok & (r >= lo) & (r <= hi)
        if sel.sum() >= 4:
            ref = float(np.median(sl[sel] + 2.0 * np.log10(r[sel])))
            break
    if ref is None or u1m <= 0:
        raise ValueError("no in-room air near the source to scale the field")
    dose = u1m * 10.0 ** (sl - ref)
    W, L = design.room.width_m, design.room.length_m
    p95 = None if pred.shell_p95_log is None else u1m * 10.0 ** (pred.shell_p95_log - ref)
    return {
        "nx": nx, "ny": ny,
        "minX": W / 2.0 - nx * vox / 2.0, "maxX": W / 2.0 + nx * vox / 2.0,
        "minY": L / 2.0 - ny * vox / 2.0, "maxY": L / 2.0 + ny * vox / 2.0,
        "dose": [None if not math.isfinite(v) else float(v) for v in dose.ravel().tolist()],
        "shell_p95": p95,
        "material": pred.material,
        "wall_mm": list(pred.wall_mm),
        "warnings": list(pred.warnings),
        "passes": len(_FIELD["passes"]),
    }
