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
