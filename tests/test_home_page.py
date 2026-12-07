"""Home v2: every figure on the page is a real result, and the page stays accessible.

The home page is presentation only (ui/home.py). These tests recompute each figure
it shows and fail if the engine, the validation examples and the page disagree.
"""

from __future__ import annotations

import html
import json
import re
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from shieldlab.physics import solver
from shieldlab.physics import sources as src
from shieldlab.regulatory import limits as reg
from shieldlab.room import engines as room_engines
from shieldlab.room import report_room
from shieldlab.room.decision_support import summarize_results
from shieldlab.room.model import RoomDesign
from ui import home, i18n
from ui.modality_config import MODALITIES

ROOT = Path(__file__).resolve().parents[1]

# Room-engine path label -> home-page copy key.
PATH_KEYS = {
    "Wall N": "p_n_wall", "Wall N · window": "p_n_window", "Wall E": "p_e_wall",
    "Wall E · door": "p_e_door", "Wall E · duct": "p_e_duct", "Wall S": "p_s_wall",
    "Wall W": "p_w_wall",
}


@pytest.fixture(scope="module")
def sample_results():
    design = RoomDesign.from_json(home.SAMPLE_PROJECT.read_text(encoding="utf-8"))
    return room_engines.AnalyticalEngine(design).evaluate_all("check")


def test_sample_statuses_are_what_the_engine_returns(sample_results):
    shown = {key: status for key, _value, status in home.SAMPLE_PATHS}
    assert set(shown) == set(PATH_KEYS.values())
    for result in sample_results:
        verdict = report_room._export_verdict(result, None).lower()
        assert shown[PATH_KEYS[result.label]] == verdict, result.label
    assert summarize_results(sample_results)["status"].lower() == home.SAMPLE_DECISION


def test_failing_openings_are_quoted_at_their_real_dose_to_goal_ratio(sample_results):
    by_label = {r.label: r for r in sample_results}
    for opening, label in (("window", "Wall N · window"), ("door", "Wall E · door")):
        ratio = 1.0 / by_label[label].margin
        assert home.SAMPLE_OVER_GOAL[opening] == f"{ratio:.1f}×"


def test_sample_inputs_match_the_project_file():
    project = json.loads(home.SAMPLE_PROJECT.read_text(encoding="utf-8"))
    walls = {w["id"]: w for w in project["walls"]}
    declared = {key: value for key, value, _ in home.SAMPLE_PATHS}
    assert declared["p_n_wall"] == f'{walls["N"]["thickness1_mm"]:g} mm'
    assert declared["p_e_wall"] == f'{walls["E"]["thickness1_mm"]:g} mm'
    assert declared["p_s_wall"] == f'{walls["S"]["thickness1_mm"]:g} mm'
    assert declared["p_w_wall"] == f'{walls["W"]["thickness1_mm"]:g} mm'
    window = walls["N"]["openings"][0]
    door, duct = walls["E"]["openings"]
    assert declared["p_n_window"] == f'{window["lead_equiv_mm"]:g} mm Pb'
    assert declared["p_e_door"] == f'{door["lead_equiv_mm"]:g} mm Pb'
    assert declared["p_e_duct"] == f'r {duct["radius_mm"]:g} mm'
    source = project["source"]
    markup = home._window_html(home._COPY["en"], "")
    assert f'{source["isotope"]} · {source["activity_MBq"]:g} MBq' in markup
    assert f'>{source["patients_per_week"]}<' in markup
    assert f'{source["residence_min"]} min' in markup
    for wall, occupancy in (("N", "T = 1"), ("S", "T = 0.5"), ("E", "T = 0.125"),
                            ("W", "T = 0.025")):
        assert f'{walls[wall]["adjacent"]["occupancy_T"]:g}' == occupancy.split()[-1]
        assert occupancy in home._PLAN_SVG


def test_proof_band_figures_are_reproduced_by_the_engine():
    goal = reg.design_goal("NCRP", "controlled", occupancy_T=1.0, override_P_weekly=0.12)
    linac = src.linac_source(384.0, "Co-60", d_primary_m=3.8, d_secondary_m=3.8,
                             U_primary=0.25)
    linac.components = [c for c in linac.components if c.name == "primary"]
    srs47 = solver.required_thickness(linac, "concrete", goal)
    rg839 = src.i131_released_patient_dose(200, "thyroid_cancer_postthyroidectomy", 1.0)
    markup = home._proof_html(home._COPY["en"], "")
    assert f"{srs47:.0f}" == "1034" and ">1034<" in markup
    assert abs(srs47 - 1033) / 1033 < 0.015          # published: 1033 mm
    assert f'{rg839["dose_mSv"]:.2f}' == "4.53" and ">4.53<" in markup


def test_modality_count_matches_the_supported_modalities():
    families = {
        "Radiography": "radiography", "CT": "ct", "dental": "dental_pan",
        "fluoro": "fluoroscopy", "mammo": "mammography", "angio": "cardiac_angiography",
        "Co-60 / 4–24 MV": "linac", "I-131": "i131", "Tc-99m": "tc99m",
        "F-18": "pet_f18", "Lu-177": "lu177",
    }
    listed = [item.strip() for item in home._COPY["en"]["v3_note"].split(",")]
    assert listed == list(families)
    assert all(key in MODALITIES for key in families.values())
    assert ">11<" in home._proof_html(home._COPY["en"], "")


def test_methods_rows_cite_sources_the_repository_records():
    refs = (ROOT / "shieldlab" / "data" / "references.json").read_text(encoding="utf-8")
    sources = (ROOT / "docs" / "DATA_SOURCES.md").read_text(encoding="utf-8")
    for needle in ("TG-108", "Oumano", "SRS 47", "NCRP 147", "NUREG/CR-5740"):
        assert needle in refs or needle in sources, needle
    assert "Simpkin" in sources


def test_both_languages_have_the_same_copy():
    assert set(home._COPY["en"]) == set(home._COPY["ar"])
    for key in ("m_rows", "scope", "barrier_li", "room_li"):
        assert len(home._COPY["en"][key]) == len(home._COPY["ar"][key])
    for language in ("en", "ar"):
        assert "{window}" in home._COPY[language]["decision_reason"]
        assert "{door}" in home._COPY[language]["decision_reason"]
        assert "{lead}" in home._COPY[language]["decision_reason"]


# --- accessibility -----------------------------------------------------------

def _luminance(hex_colour: str) -> float:
    rgb = [int(hex_colour.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast(fg: str, bg: str) -> float:
    hi, lo = sorted((_luminance(fg), _luminance(bg)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


# Text colour on its background, as set in ui/home.py.
TEXT_PAIRS = [
    ("#102A43", "#F5F7FA"), ("#0B7285", "#F5F7FA"), ("#334E68", "#F5F7FA"),
    ("#334E68", "#FFFFFF"), ("#52606D", "#FFFFFF"), ("#486581", "#FFFFFF"),
    ("#52606D", "#F8FAFC"), ("#5C3D00", "#FFF4D6"), ("#4A3500", "#FFF4D6"),
    ("#8A1C12", "#FFF1F0"), ("#5A130C", "#FFF1F0"), ("#14532D", "#EAF6EE"),
    ("#7A4F00", "#FFF8E6"), ("#9BD8DE", "#102A43"), ("#9FB3C8", "#102A43"),
    ("#BCCCDC", "#102A43"), ("#D9E2EC", "#102A43"), ("#FFFFFF", "#102A43"),
    ("#D9E2EC", "#0B1F33"), ("#9BD8DE", "#0B1F33"), ("#F5F7FA", "#102A43"),
    ("#9FB3C8", "#0B1F33"), ("#F6C343", "#0B1F33"), ("#14532D", "#FFFFFF"),
    ("#7A4F00", "#FFFBF0"), ("#8A1C12", "#FFFFFF"), ("#3E4C59", "#F8FAFC"),
    ("#0B7285", "#FFFFFF"), ("#102A43", "#FFFFFF"),
]


@pytest.mark.parametrize("fg, bg", TEXT_PAIRS)
def test_text_contrast_meets_wcag_aa(fg, bg):
    assert contrast(fg, bg) >= 4.5, (fg, bg, round(contrast(fg, bg), 2))


def test_every_text_colour_in_the_page_css_is_covered():
    """A new text colour must be added to TEXT_PAIRS (and so be contrast-checked)."""
    css = home._CSS
    used = {m.upper() for m in re.findall(r"(?<![-\w])color:(#[0-9A-Fa-f]{6})", css)}
    checked = {fg.upper() for fg, _ in TEXT_PAIRS}
    assert used <= checked, sorted(used - checked)


@pytest.mark.parametrize("language", ["en", "ar"])
def test_status_is_never_colour_alone(language):
    copy = home._COPY[language]
    markup = home._window_html(copy, i18n.html_attributes())
    for _key, _value, status in home.SAMPLE_PATHS:
        assert f'class="slh-tag {status}"' in markup
    for status in ("pass", "review", "fail"):
        word = html.escape(copy["tag_" + status])
        assert re.search(rf'slh-tag {status}"><svg[^>]*aria-hidden="true">.*?</svg>{re.escape(word)}',
                         markup), status
    ladder = home._ladder_html(copy, "")
    for status in ("pass", "review", "fail", "ne"):
        assert html.escape(copy["st_" + status]) in ladder


# --- app behaviour -----------------------------------------------------------

def test_sample_project_loads_and_validates():
    design = home.load_sample_design()
    assert design.source.isotope == "F-18"


@pytest.mark.parametrize("language, direction", [("en", "ltr"), ("ar", "rtl")])
def test_home_renders_v2_sections(language, direction):
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)
    app.session_state[i18n.LANGUAGE_KEY] = language
    app.run()
    assert not app.exception
    markup = "".join(el.proto.body for el in app.get("markdown"))
    copy = home._COPY[language]
    for key in ("h1_a", "h1_a2", "h1_b", "s2_h", "s3_h", "s4_h", "s5_h", "cta_h",
                "footer_tag"):
        assert html.escape(copy[key]) in markup, key
    assert f'dir="{direction}"' in markup
    assert 'id="slh-sample"' in markup and 'id="slh-scope"' in markup
    assert home.DATA_SOURCES_URL in markup
    buttons = {b.label for b in app.button}
    assert copy["cta_sample"] in buttons


def test_room_designer_opens_the_sample_in_check_mode():
    app = AppTest.from_file(str(ROOT / "pages" / "1_Room_Designer.py"), default_timeout=120)
    app.session_state["_pending_design"] = home.load_sample_design()
    app.session_state["_pending_design_origin"] = "Sample project"
    app.session_state["_pending_mode"] = "Check"
    app.run()
    assert not app.exception
    assert app.session_state["mode_radio"] == "Check"
    assert app.session_state["design"].source.activity_MBq == 555


def test_project_files_with_whole_numbers_load_as_floats():
    design = RoomDesign.from_json(home.SAMPLE_PROJECT.read_text(encoding="utf-8"))
    assert isinstance(design.source.activity_MBq, float)
    assert isinstance(design.source.patients_per_week, float)
    assert isinstance(design.walls[1].openings[1].radius_mm, float)
    assert design.walls[0].openings[0].kind == "window"
