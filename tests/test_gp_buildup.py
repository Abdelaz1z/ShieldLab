"""ANS-6.4.3 G-P exposure build-up factors (NUREG/CR-5740) and their use.

The coefficients in shieldlab/data/buildup_gp.json were transcribed from the
report's Table 5.1 by tools/extract_ans643.py. These tests reproduce the report's
OWN tabulated build-up factors (Table 3, tests/data/ans643_reference.json, a
separate table of the same report) at every energy and depth it lists, within the
maximum deviation the report states for each fit, and pin a set of values read
directly from the scanned pages.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from shieldlab import data_loader as dl
from shieldlab.physics import barriers as ba
from shieldlab.physics import beams as bm
from shieldlab.physics import buildup as bu
from shieldlab.physics import solver
from shieldlab.physics import sources as src
from shieldlab.physics import transmission as tx
from shieldlab.regulatory import limits as reg

REFERENCE = json.loads(
    (Path(__file__).parent / "data" / "ans643_reference.json").read_text(encoding="utf-8"))
MEDIA = ["water", "concrete", "iron", "lead"]
# Three significant figures in Table 3: half a unit in the last digit is up to 0.5 %
# (at 1.00), and the report's stated maximum deviation is itself rounded.
ROUNDING = 0.012


def _row(medium, energy):
    table = bu.media()[medium]["gp_exposure"]
    i = next(k for k, e in enumerate(table["energy_MeV"]) if math.isclose(e, energy))
    return (table["b"][i], table["c"][i], table["a"][i], table["Xk"][i], table["d"][i]), \
        table["max_dev_pct"][i]


# --- provenance ---------------------------------------------------------------

def test_coefficients_carry_their_source():
    data = dl.buildup_gp()
    assert data["source"]["report"].startswith("NUREG/CR-5740")
    assert data["source"]["osti_id"] == "5441669"
    assert data["source"]["url"] == "https://www.osti.gov/biblio/5441669"
    for medium in MEDIA:
        entry = data["media"][medium]
        assert entry["gp_exposure"]["page"].startswith("II-")
        assert entry["interface_correction"]["page"].startswith("II-")
        assert len(entry["mu_rho_cm2_g"]["pages"]) == 2


def test_each_mapped_material_names_a_shipped_medium():
    mapped = {m: bu.medium_for(m) for m in dl.materials()["materials"]}
    assert mapped["steel"] == "iron"
    assert mapped["lead"] == "lead"
    assert mapped["concrete"] == "concrete"
    assert mapped["water"] == "water"
    assert {v for v in mapped.values() if v} <= set(MEDIA)


# --- the coefficients reproduce the report's tabulated build-up factors -------

@pytest.mark.parametrize("medium", MEDIA)
def test_gp_reproduces_every_tabulated_exposure_buildup_factor(medium):
    mfps = REFERENCE["mfp"]
    checked = 0
    for energy_text, values in REFERENCE["media"][medium]["values"].items():
        coefficients, max_dev = _row(medium, float(energy_text))
        for x, tabulated in zip(mfps, values):
            if tabulated is None:
                continue
            computed = bu.gp_buildup(x, *coefficients)
            assert computed == pytest.approx(tabulated, rel=max_dev / 100 + ROUNDING), (
                f"{medium} {energy_text} MeV at {x} mfp: G-P {computed:.4g} vs "
                f"Table 3 {tabulated:.4g} (stated fit error {max_dev} %)")
            checked += 1
    assert checked >= 25 * 16 - 2          # every energy and depth (lead has 31 energies)


# Values read from the scanned pages of NUREG/CR-5740 (Table 5.1 p. II-85 and
# Table 3 p. II-33, iron; Table 3 p. II-40, lead; Table 3 p. II-44, concrete;
# Table 3 p. II-42, water), not from the OCR layer.
@pytest.mark.parametrize("medium,energy,mfp,tabulated", [
    ("iron", 1.0, 1, 1.85), ("iron", 1.0, 10, 15.8), ("iron", 1.0, 40, 114),
    ("iron", 0.5, 10, 19.1), ("iron", 0.3, 20, 36.4), ("iron", 0.1, 5, 2.07),
    ("iron", 3.0, 20, 19.4),
    ("lead", 1.0, 10, 3.51), ("lead", 0.5, 4, 1.62), ("lead", 3.0, 20, 12.9),
    ("concrete", 1.0, 10, 20.7), ("concrete", 0.5, 5, 12.2),
    ("water", 1.0, 10, 26.1), ("water", 0.5, 20, 252.0),
])
def test_gp_matches_values_read_from_the_scanned_tables(medium, energy, mfp, tabulated):
    coefficients, max_dev = _row(medium, energy)
    assert bu.gp_buildup(mfp, *coefficients) == pytest.approx(
        tabulated, rel=max_dev / 100 + ROUNDING)


def test_iron_coefficients_match_the_scanned_table():
    """Table 5.1, p. II-85, 'G-P Exposure Buildup Factor Coefficients, Iron'."""
    assert _row("iron", 1.0)[0] == (1.841, 1.250, -0.048, 19.49, 0.0140)
    assert _row("iron", 0.5)[0] == (1.967, 1.240, -0.039, 8.34, -0.0074)
    assert _row("iron", 0.3)[0] == (1.973, 1.095, -0.009, 11.86, -0.0183)


# --- the formula ----------------------------------------------------------------

@pytest.mark.parametrize("medium", MEDIA)
def test_formula_properties(medium):
    table = bu.media()[medium]["gp_exposure"]
    for i, energy in enumerate(table["energy_MeV"]):
        coefficients = (table["b"][i], table["c"][i], table["a"][i], table["Xk"][i],
                        table["d"][i])
        assert bu.gp_buildup(0.0, *coefficients) == 1.0
        assert bu.gp_buildup(1.0, *coefficients) == pytest.approx(coefficients[0], rel=1e-9)
        depths = [0.25 * k for k in range(0, 1201)]           # to 300 mfp
        logs = [bu.row_log_buildup(medium, i, x) for x in depths]
        assert all(v >= 0.0 for v in logs)
        assert all(b >= a - 1e-12 for a, b in zip(logs, logs[1:])), (
            f"{medium} {energy} MeV: build-up must not fall with depth")
        # The transmission B exp(-x), capped at 1 as layer_transmission does (the
        # infinite-medium kernel exceeds 1 in the first mfp of water at 60-150 keV),
        # must never rise with depth, or a thickness search could fail.
        log_t = [min(0.0, v - x) for v, x in zip(logs, depths)]
        assert all(b <= a + 1e-12 for a, b in zip(log_t, log_t[1:])), (
            f"{medium} {energy} MeV: transmission must not rise with depth")
        assert all(b < a for a, b in zip(log_t[40:], log_t[41:])), (
            f"{medium} {energy} MeV: transmission must fall beyond 10 mfp")


def test_raw_formula_beyond_40_mfp_is_not_used_where_it_turns_down():
    """For water the G-P fit itself decreases after about 50 mfp; the continuation
    keeps growing instead."""
    i = bu.media()["water"]["gp_exposure"]["energy_MeV"].index(0.5)
    row = _row("water", 0.5)[0]
    assert bu.gp_buildup(70, *row) < bu.gp_buildup(50, *row)
    assert bu.row_log_buildup("water", i, 70) > bu.row_log_buildup("water", i, 50)


def test_log_space_formula_agrees_with_the_direct_form():
    b, c, a, xk, d = 1.841, 1.250, -0.048, 19.49, 0.0140
    for x in (0.5, 3, 12, 37):
        k = bu.gp_k(x, c, a, xk, d)
        direct = 1 + (b - 1) * (k ** x - 1) / (k - 1)
        assert bu.gp_buildup(x, b, c, a, xk, d) == pytest.approx(direct, rel=1e-12)


def test_deep_lead_near_the_k_edge_does_not_overflow():
    coefficients, _ = _row("lead", 0.089)
    value = bu.gp_log_buildup(300.0, *coefficients)
    assert math.isfinite(value) and value > math.log(2.36e12)


# --- energy interpolation ---------------------------------------------------------

@pytest.mark.parametrize("medium", MEDIA)
def test_interpolation_is_an_upper_envelope_of_its_neighbours(medium):
    grid = bu.media()[medium]["gp_exposure"]["energy_MeV"]
    edges = dl.materials()["materials"].get(
        {"iron": "steel"}.get(medium, medium), {}).get("absorption_edges_MeV", [])
    for lo, hi in zip(grid, grid[1:]):
        if any(lo < e < hi for e in edges):
            continue
        energy = math.sqrt(lo * hi)
        for x in (1, 5, 10, 20, 40):
            value, clamped = bu.exposure_buildup(medium, energy, x, edges)
            b_lo, _ = bu.exposure_buildup(medium, lo, x, edges)
            b_hi, _ = bu.exposure_buildup(medium, hi, x, edges)
            assert not clamped
            assert value >= max(b_lo, b_hi) * (1 - 1e-12)


@pytest.mark.parametrize("medium,material", [("water", "water"), ("concrete", "concrete"),
                                             ("iron", "steel"), ("lead", "lead")])
def test_transmission_never_rises_with_depth_at_interpolated_energies(medium, material):
    edges = dl.materials()["materials"][material].get("absorption_edges_MeV", [])
    for k in range(60):
        energy = math.exp(math.log(0.012) + k * math.log(1000) / 59)   # 12 keV - 12 MeV
        try:
            depths = [0.5 * j for j in range(241)]                      # to 120 mfp
            log_t = [min(0.0, bu.exposure_log_buildup(medium, energy, x, edges)[0] - x)
                     for x in depths]
        except ValueError:
            continue                                                    # across an edge
        assert all(b <= a + 1e-12 for a, b in zip(log_t, log_t[1:])), (medium, energy)


def test_point_kernel_materials_are_labelled_separately_from_narrow_beam():
    beams = [bm.Beam(kind=bm.KIND_RADIONUCLIDE, nuclide="I-131")]
    kernel = bm.point_kernel_materials_for(beams)
    narrow = bm.narrow_beam_materials_for(beams)
    assert "water" in kernel and not set(kernel) & set(narrow)
    assert "gypsum" in narrow


def test_interpolation_never_crosses_the_lead_k_edge():
    edges = dl.materials()["materials"]["lead"]["absorption_edges_MeV"]
    with pytest.raises(ValueError, match="absorption edge"):
        bu.exposure_buildup("lead", 0.0885, 5.0, edges)
    assert bm.data_path(bm.Beam(kind=bm.KIND_MONO, mono_energy_MeV=0.0885), "lead") is bm.PATH_NONE


def test_energies_outside_the_data_use_the_nearest_row_and_say_so():
    low, clamped = bu.exposure_buildup("water", 0.010, 5.0)
    assert clamped and low == bu.exposure_buildup("water", 0.015, 5.0)[0]
    exact, clamped = bu.exposure_buildup("water", 0.015, 5.0)
    assert not clamped


def test_leave_one_out_envelope_bounds_the_tabulated_values():
    """Predict each tabulated energy from its neighbours only (intervals twice as wide
    as in use). The envelope may under-predict by at most 6 %; plain log-log
    interpolation, which this replaced, misses by up to 25 %."""
    worst = 0.0
    for medium in ("water", "concrete", "iron"):
        table = bu.media()[medium]["gp_exposure"]
        grid = table["energy_MeV"]
        values = REFERENCE["media"][medium]["values"]
        for i in range(2, len(grid) - 2):
            thinned = {k: [v for j, v in enumerate(table[k]) if j != i]
                       for k in ("energy_MeV", "b", "c", "a", "Xk", "d")}
            original = bu.media()[medium]["gp_exposure"]
            try:
                bu.media()[medium]["gp_exposure"] = {**original, **thinned}
                for x, tabulated in zip(REFERENCE["mfp"], values[f"{grid[i]:g}"]):
                    predicted, _ = bu.exposure_buildup(medium, grid[i], x)
                    worst = min(worst, predicted / tabulated - 1)
            finally:
                bu.media()[medium]["gp_exposure"] = original
    assert worst > -0.06


# --- application to a layer -------------------------------------------------------

def test_interface_correction_follows_table_7_and_never_lowers_dose():
    assert bu.interface_factor("iron", 0.06) == pytest.approx(1.66)
    assert bu.interface_factor("lead", 1.0) == pytest.approx(1.10)
    assert bu.interface_factor("concrete", 0.2) == pytest.approx(1.11)
    assert bu.interface_factor("water", 0.1) == 1.0          # Table 7 gives 0.97
    assert bu.interface_factor("iron", 10.0) == pytest.approx(1.01)  # held at 3 MeV


def test_depth_uses_mu_without_coherent_scattering():
    for medium in MEDIA:
        tab = bu.media()[medium]["mu_rho_cm2_g"]
        assert all(n <= w for n, w in zip(tab["without_coherent"], tab["with_coherent"]))
    beam = bm.Beam(kind=bm.KIND_MONO, mono_energy_MeV=0.5)
    mu_rho, density = bm._mono_params(beam, "steel")
    _, factor = bm.gp_layer(beam, "steel", 100.0)
    with_coherent_mfp = mu_rho * density / 1000 * 10.0
    assert factor.mfp == pytest.approx(with_coherent_mfp * bu.coherent_ratio("iron", 0.5))
    assert factor.mfp < with_coherent_mfp


@pytest.mark.parametrize("material,medium", [("steel", "iron"), ("lead", "lead"),
                                             ("water", "water")])
def test_material_mu_matches_the_reports_table_1b(material, medium):
    """The coherent ratio is applied to the app's own mu/rho; for the same substance
    the app's NIST values and the report's Table 1b must agree."""
    grid, mu, _ = bm.mu_rho_grid_for(material)
    tab = bu.media()[medium]["mu_rho_cm2_g"]
    for energy, value in zip(grid, mu):
        if energy >= 0.03 and energy in tab["energy_MeV"]:
            reference = tab["with_coherent"][tab["energy_MeV"].index(energy)]
            assert value == pytest.approx(reference, rel=0.01), (material, energy)


@pytest.mark.parametrize("material", ["steel", "lead", "concrete", "water"])
def test_point_kernel_never_transmits_less_than_the_narrow_beam_model(material):
    for energy in (0.06, 0.1405, 0.2, 0.364, 0.511, 0.662, 1.0, 1.25, 2.0, 5.0):
        beam = bm.Beam(kind=bm.KIND_MONO, mono_energy_MeV=energy)
        if bm.data_path(beam, material) is bm.PATH_NONE:
            continue
        assert bm.data_path(beam, material) == bm.PATH_BUILDUP
        for thickness in (1.0, 10.0, 50.0, 150.0, 400.0):
            narrow = tx.mu_buildup_transmission(thickness, *bm._mono_params(beam, material), 1.0)
            assert bm.transmission_of_layer(beam, material, thickness) >= narrow


def test_transmission_stays_a_fraction():
    beam = bm.Beam(kind=bm.KIND_MONO, mono_energy_MeV=0.08)
    for thickness in (0.5, 5.0, 50.0):
        assert 0.0 < bm.transmission_of_layer(beam, "water", thickness) <= 1.0


def test_materials_without_an_ans643_medium_stay_narrow_beam():
    beam = bm.Beam(kind=bm.KIND_MONO, mono_energy_MeV=0.364)
    for material in ("brick", "gypsum", "plate_glass", "wood"):
        assert bm.data_path(beam, material) == bm.PATH_NARROW


def test_depth_beyond_40_mfp_is_extrapolated_and_flagged():
    beam = bm.Beam(kind=bm.KIND_MONO, mono_energy_MeV=0.5)
    _, deep = bm.gp_layer(beam, "lead", 300.0)
    _, edge = bm.gp_layer(beam, "lead", 200.0)
    assert deep.beyond_data and not edge.beyond_data
    assert deep.exposure > edge.exposure             # continued, not clamped
    assert any("40 mfp" in note for note in bm.buildup_notes(beam, "lead", 300.0))


def test_solver_review_names_a_buildup_extrapolation():
    source = src.SourceTerm(modality="test", unit="mGy/week", period="week")
    source.components.append(src.Component(
        "primary", 1.0, bm.Beam(kind=bm.KIND_MONO, mono_energy_MeV=0.5)))
    reasons = solver.model_review_reasons(source, ba.Barrier().add("lead", 300.0))
    assert any("40 mfp" in reason for reason in reasons)
    goal = reg.DesignGoal(P_weekly=0.02, unit="mGy/week", area_type="uncontrolled",
                          framework="NCRP", occupancy_T=1.0, basis="test", refs=[])
    evaluation = solver.evaluate(source, ba.Barrier().add("lead", 300.0), goal)
    assert any("40 mfp" in note for note in evaluation.notes)
