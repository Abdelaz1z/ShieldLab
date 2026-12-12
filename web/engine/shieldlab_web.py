"""Browser bridge: the web app calls these functions through Pyodide.

Everything takes and returns JSON strings, so the JavaScript side never touches
Python objects. The physics is the unmodified `shieldlab` package.
"""

from __future__ import annotations

import json
import math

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

    barrier = ba.Barrier()
    for layer in p.get("layers", []):
        if layer["material"] in available:
            barrier.add(layer["material"], max(0.0, float(layer["thickness"])))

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
            "merged": barrier.merge_adjacent().describe() if barrier.was_merged() else None,
            "areal_density": ev.areal_density_kg_m2,
            "equivalents": ev.equivalents,
            "components": [{"name": c.name, "unshielded": c.unshielded,
                            "transmission": c.transmission, "transmitted": c.transmitted}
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
