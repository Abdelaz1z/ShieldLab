"""The website's Pyodide bridge (web/engine/shieldlab_web.py) must keep working
against the physics package: every modality assesses, and the answer matches
calling the solver directly."""

import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "web", "engine"))
sys.path.insert(0, os.path.join(ROOT, "ui"))

import shieldlab_web as web  # noqa: E402
from shieldlab.physics import barriers as ba, solver, sources as src  # noqa: E402
from shieldlab.regulatory import limits as reg  # noqa: E402

CATALOG = json.loads(web.catalog())


def _inputs(m):
    if m["builder"] == "diagnostic":
        return {"kvp": m["default_kvp"], "patients": m["default_patients"],
                "d_primary": m["default_d_primary"], "d_secondary": m["default_d_secondary"]}
    if m["builder"] == "ct":
        return {"exams": [{"exam": "head", "dlp": 1200, "exams": 100}], "distance": 3, "kvp": 120}
    if m["builder"] == "linac":
        return {"energy": m["default_mv"], "workload": m["default_W"], "d_primary": 4,
                "d_secondary": 4, "use_factor": 0.25, "imrt": 1, "scatter_angle": 90}
    return {"activity": m["default_activity"], "distance": m["default_d"], "hours": 40}


@pytest.mark.parametrize("modality", CATALOG["modalities"], ids=lambda m: m["key"])
def test_every_modality_assesses(modality):
    out = json.loads(web.assess(json.dumps({
        "modality": modality["key"], "inputs": _inputs(modality),
        "layers": [{"material": "concrete", "thickness": 200}],
        "framework": "NCRP", "area_type": "controlled", "occupancy": 1})))
    assert "error" not in out, out.get("error")
    assert out["result"]["status"] in {"PASS", "REVIEW", "FAIL"}
    assert out["options"] and out["profile"]


def test_bridge_matches_direct_solver_call():
    payload = {"modality": "radiography", "framework": "NCRP", "area_type": "uncontrolled",
               "occupancy": 1, "layers": [{"material": "gypsum", "thickness": 16},
                                          {"material": "lead", "thickness": 1}],
               "inputs": {"kvp": 100, "patients": 112, "d_primary": 2, "d_secondary": 1.5}}
    out = json.loads(web.assess(json.dumps(payload)))
    source = src.diagnostic_source("rad_room_all", 112, 2, 1.5, kvp=100)
    barrier = ba.Barrier().add("gypsum", 16).add("lead", 1)
    direct = solver.evaluate(source, barrier, reg.design_goal("NCRP", "uncontrolled"))
    assert out["result"]["transmitted"] == pytest.approx(direct.transmitted_total)
    assert out["result"]["status"] == direct.verdict.status
    assert out["profile"][-1][1] == pytest.approx(direct.transmitted_total)


def test_report_data_describes_the_barrier_that_was_evaluated():
    """The report prints these fields: the layers actually used (a material the beam has no data
    for is left out of the calculation and must be named), and a citation for every reference."""
    linac = next(m for m in CATALOG["modalities"] if m["builder"] == "linac")
    out = json.loads(web.assess(json.dumps({
        "modality": linac["key"], "inputs": _inputs(linac),
        "layers": [{"material": "concrete", "thickness": 1200}, {"material": "no_such_material", "thickness": 5},
                   {"material": "concrete", "thickness": 0}],
        "framework": "IAEA_NRRC", "area_type": "controlled", "occupancy": 1})))
    assert out["result"]["layers"] == [{"material": "concrete", "thickness": 1200}]
    assert out["result"]["skipped"] == ["no_such_material"]
    keys = [r["key"] for r in out["references"]]
    assert "NRRC_R01" in keys and len(keys) == len(set(keys))
    assert all(r["text"] and r["text"] != r["key"] for r in out["references"])
    assert all(c["detail"] for c in out["result"]["components"])


@pytest.mark.parametrize("key,missing", [("radiography", True), ("radiography_chest_bucky", False), ("ct", False)])
def test_a_primary_beam_the_engine_cannot_include_is_reported(key, missing):
    m = next(x for x in CATALOG["modalities"] if x["key"] == key)
    out = json.loads(web.assess(json.dumps({
        "modality": key, "inputs": _inputs(m), "layers": [{"material": "lead", "thickness": 1}],
        "framework": "NCRP", "area_type": "controlled", "occupancy": 1})))
    assert out["result"]["primary_missing"] is missing


def test_room_report_data_matches_the_goals_used():
    design = json.loads(web.room_catalog())["default"]
    out = json.loads(web.room_assess(json.dumps({"design": design, "mode": "check"})))
    occupancy = {w["id"]: w["adjacent"]["occupancy_T"] for w in design["walls"]}
    for p in out["paths"]:
        if p["goal_over_T"] is not None:
            assert out["goals"][p["wall"]]["P_weekly"] / occupancy[p["wall"]] == pytest.approx(p["goal_over_T"])
    assert out["references"] and all(r["text"] != r["key"] for r in out["references"])


def test_bad_input_returns_error_not_exception():
    out = json.loads(web.assess(json.dumps({"modality": "ct", "inputs": {"exams": [], "distance": 3, "kvp": 120},
                                            "layers": [], "framework": "NCRP",
                                            "area_type": "controlled", "occupancy": 1})))
    assert "error" in out


def test_web_translations_are_in_sync_with_the_app():
    """web/src/i18n/generated.json is exported from ui/i18n.py and ui/home.py;
    rerun tools/export_web_i18n.py after changing either."""
    from ui import home, i18n

    path = os.path.join(ROOT, "web", "src", "i18n", "generated.json")
    with open(path, encoding="utf-8") as fh:
        exported = json.load(fh)
    current = json.loads(json.dumps({"en": i18n.MESSAGES["en"], "ar": i18n.MESSAGES["ar"],
                                     "terms": i18n._ARABIC_TERMS, "home": home._COPY}))
    assert exported == current


# ---------------------------------------------------------------------------
# Room Designer bridge
# ---------------------------------------------------------------------------
EXAMPLE = os.path.join(ROOT, "examples", "pet_uptake_representative.json")


def test_room_catalog_lists_broad_beam_materials():
    cat = json.loads(web.room_catalog())
    assert cat["isotopes"] == ["Tc-99m", "F-18", "I-131", "Lu-177"]
    for iso in cat["isotopes"]:
        assert "concrete" in cat["wall_materials"][iso] and "lead" in cat["wall_materials"][iso]
    assert [o["T"] for o in cat["occupancy"]] == [1.0, 0.5, 0.2, 0.125, 0.05, 0.025]


@pytest.mark.parametrize("mode", ["check", "design"])
def test_room_assess_matches_engine(mode):
    from shieldlab.room import decision_support
    from shieldlab.room.engines import AnalyticalEngine
    from shieldlab.room.model import RoomDesign

    with open(EXAMPLE) as f:
        design = json.load(f)
    out = json.loads(web.room_assess(json.dumps({"design": design, "mode": mode})))
    assert "error" not in out and "errors" not in out

    expected = AnalyticalEngine(RoomDesign.from_json(json.dumps(design))).evaluate_all(mode)
    assert [p["label"] for p in out["paths"]] == [r.barrier_id for r in expected]
    for got, ref in zip(out["paths"], expected):
        assert got["passes"] == ref.passes
        if ref.dose_mSv_wk is None:
            assert got["dose"] is None
        else:
            assert got["dose"] == pytest.approx(ref.dose_mSv_wk, rel=1e-12)
    summary = decision_support.summarize_results(expected)
    assert out["counts"]["failed"] == summary["failed_count"]
    assert out["status"] in ("PASS", "REVIEW", "FAIL")
    if summary["status"] == "FAIL":
        assert out["status"] == "FAIL"
    assert out["unshielded_1m"] > 0


def test_room_invalid_design_reports_errors():
    with open(EXAMPLE) as f:
        design = json.load(f)
    design["source"]["x_m"] = 99
    out = json.loads(web.room_assess(json.dumps({"design": design, "mode": "check"})))
    assert out["errors"]


# ---------------------------------------------------------------- dose-field simulation
def test_field_bridge_matches_field_model(monkeypatch):
    """The worker-driven passes (field_step / field_input / field_put) give the same field as
    FieldModel.predict with its own ONNX session."""
    np = pytest.importorskip("numpy")
    ort = pytest.importorskip("onnxruntime")
    from shieldlab.room import field_surrogate as fs
    from shieldlab.room.model import RoomDesign

    onnx = os.path.join(ROOT, "models", "field_unet", "field_unet.onnx")
    if not os.path.exists(onnx):
        pytest.skip("field U-Net not in this checkout")
    design = RoomDesign.default()
    direct = fs.FieldModel().predict(design)
    assert direct is not None

    # the bridge re-points FieldModel at the worker; undo that after the test
    for name in ("_MODEL", "_NORM", "_BACKEND", "_TRIED", "_log_dose"):
        monkeypatch.setattr(fs.FieldModel, name, fs.FieldModel.__dict__[name])
    monkeypatch.setitem(web._FIELD, "ready", False)
    monkeypatch.setitem(web._FIELD, "passes", {})

    class Buffer:  # stands in for the JS Float32Array the worker hands back
        def __init__(self, a):
            self.a = a

        def to_bytes(self):
            return self.a.tobytes()

    sess = ort.InferenceSession(onnx, providers=["CPUExecutionProvider"])
    u1m = json.loads(web.room_assess(json.dumps({"design": json.loads(design.to_json()), "mode": "check"})))["unshielded_1m"]
    payload = json.dumps({"design": json.loads(design.to_json()), "unshielded_1m": u1m})
    passes = 0
    while True:
        out = json.loads(web.field_step(payload))
        assert "error" not in out, out.get("error")
        if "need" not in out:
            break
        y = sess.run(["logdose"], {"input": web.field_input()[None]})[0]
        web.field_put(out["need"], Buffer(y.astype(np.float32).ravel()))
        passes += 1
    assert 1 <= passes <= 4

    dose = np.array([np.nan if v is None else v for v in out["dose"]]).reshape(out["ny"], out["nx"])
    ref = direct.log_dose[direct.z_index]
    assert np.array_equal(np.isfinite(dose), np.isfinite(ref))
    shift = np.log10(dose[np.isfinite(dose)]) - ref[np.isfinite(ref)]
    assert np.ptp(shift) < 1e-4          # same field, one calibration constant
    assert out["shell_p95"] > 0 and out["material"] == direct.material
