"""Steel as a broad-beam material for gamma-emitting radionuclides.

Steel's radionuclide fits in radionuclides.json are derived (tools/derive_steel_tvl.py):
the ENSDF spectrum carried through the ANS-6.4.3 point kernel, summed by air kerma,
and fitted with the Archer model at or above that curve and above published curves.
These tests re-derive the curve with the runtime code and check the fits against it,
against AAPM TG-108 (511 keV iron) and the method against IAEA SRS 47 Table 22
(NCRP 49 broad-beam steel data for Co-60, Cs-137 and Ir-192).
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from shieldlab import data_loader as dl
from shieldlab.physics import barriers as ba
from shieldlab.physics import beams as bm
from shieldlab.physics import optimize
from shieldlab.physics import solver
from shieldlab.physics import sources as src
from shieldlab.physics import spectra as sp
from shieldlab.physics import transmission as tx
from shieldlab.regulatory import limits as reg
from shieldlab.room import engines as room_engines
from shieldlab.room import surrogate_e as sur_e

APP_NUCLIDES = list(dl.radionuclides()["radionuclides"])
VALIDATION = json.loads(
    (Path(__file__).parent / "data" / "steel_tvl_validation.json").read_text(encoding="utf-8"))
# IAEA SRS 47 (2006) Table 22, p. 109, steel columns (mm), from NCRP 49 Appendix D.
SRS47_STEEL = {"Co-60": (87, 71), "Cs-137": (69, 53), "Ir-192": (49, 43)}
# AAPM TG-108 Table V, iron, 511 keV: alpha, beta (cm^-1), gamma.
TG108_IRON = (0.5704, -0.3063, 0.6326)


def _steel(nuclide):
    return dl.radionuclides()["radionuclides"][nuclide]["shielding"]["steel"]


def _fit(nuclide, x_mm):
    beam = bm.Beam(kind=bm.KIND_RADIONUCLIDE, nuclide=nuclide)
    return bm.transmission_of_layer(beam, "steel", x_mm)


def _depths(nuclide, step=2.0):
    """Thicknesses from 0 to the end of the fit range."""
    end = _steel(nuclide)["fit_range"]["max_thickness_mm"]
    return [step * k for k in range(int(end / step) + 1)]


# --- steel is a first-class broad-beam material ---------------------------------

@pytest.mark.parametrize("nuclide", APP_NUCLIDES)
def test_steel_is_broad_beam_and_offered_for_room_walls(nuclide):
    beam = bm.Beam(kind=bm.KIND_RADIONUCLIDE, nuclide=nuclide)
    assert bm.data_path(beam, "steel") == bm.PATH_BROAD
    assert "steel" in room_engines.usable_wall_materials(nuclide)
    assert "steel" not in bm.narrow_beam_materials(beam)


@pytest.mark.parametrize("nuclide", APP_NUCLIDES)
def test_steel_entry_carries_its_provenance(nuclide):
    entry = _steel(nuclide)
    assert entry["derived"] == "_steel_note"
    assert {"NUREG_CR5740", "IAEA_LIVECHART", "HUBBELL"} <= set(entry["ref"])
    references = dl.references()
    assert all(key in references for key in entry["ref"])
    assert entry["fit_range"]["min_transmission"] == 1e-6


def test_steel_wins_no_badge_for_iodine_on_physical_grounds():
    """Steel is eligible now; for 364 keV it is neither cheapest, thinnest nor lightest."""
    source = src.radionuclide_point_source("I-131", 200.0, 3.0, hours_per_week=40.0)
    goal = reg.design_goal("NCRP", "controlled", occupancy_T=1.0)
    steel = next(o for o in optimize.rank_options(source, goal) if o.material == "steel")
    assert not steel.narrow_beam and not steel.review_required
    assert not (steel.is_cheapest or steel.is_thinnest or steel.is_lightest)


# --- the fits are conservative against the derivation ---------------------------

@pytest.mark.parametrize("nuclide", APP_NUCLIDES)
def test_fit_is_at_or_above_the_derived_spectrum_curve(nuclide):
    worst_short, worst_over = 0.0, 1.0
    for x in _depths(nuclide):
        derived = sp.spectrum_transmission(nuclide, "steel", x)
        fit = _fit(nuclide, x)
        if derived <= 0.9:
            assert fit >= derived * (1 - 1e-9), (nuclide, x, fit, derived)
            worst_over = max(worst_over, fit / derived)
        else:                                   # point-kernel plateau of thin layers
            worst_short = max(worst_short, 1 - fit / derived)
    assert worst_short < 0.10, f"{nuclide}: thin-layer shortfall {worst_short:.1%}"
    # One Archer curve cannot follow a local TVL that falls and then rises again
    # (Lu-177's minor 250/321 keV lines take over at depth), so it over-estimates in
    # between: by up to 1.72x for Lu-177, 1.56x for F-18 (TG-108 envelope).
    assert worst_over < 1.8, f"{nuclide}: fit is {worst_over:.2f}x the derived curve"


@pytest.mark.parametrize("nuclide", APP_NUCLIDES)
def test_fit_asymptote_is_no_steeper_than_the_derived_curve(nuclide):
    entry = _steel(nuclide)
    end = entry["fit_range"]["max_thickness_mm"]
    a = sp.thickness_for(nuclide, "steel", 1e-5)
    local_tvl = (end - a) / math.log10(1e-5 / sp.spectrum_transmission(nuclide, "steel", end))
    assert math.log(10) / entry["archer"]["alpha_per_mm"] >= local_tvl * 0.999


def test_f18_fit_is_at_or_above_tg108_iron():
    for x in _depths("F-18"):
        published = tx.archer_transmission(x / 10.0, *TG108_IRON)
        if published <= 0.9:
            assert _fit("F-18", x) >= published, x


def test_tg108_values_as_published():
    """Spot values of the TG-108 iron fit quoted in its transmission table discussion
    (about 0.36 at 3 cm and 0.15 at 5 cm)."""
    assert tx.archer_transmission(3.0, *TG108_IRON) == pytest.approx(0.36, abs=0.005)
    assert tx.archer_transmission(5.0, *TG108_IRON) == pytest.approx(0.148, abs=0.005)


# --- the method against published broad-beam steel data -------------------------

@pytest.mark.parametrize("nuclide", sorted(SRS47_STEEL))
def test_method_is_conservative_in_the_first_tenth_value_layer(nuclide):
    tvl1, _ = SRS47_STEEL[nuclide]
    assert sp.spectrum_transmission(nuclide, "steel", tvl1) > 0.1
    assert sp.thickness_for(nuclide, "steel", 0.1) >= tvl1


def test_method_is_conservative_for_ir192_at_every_depth():
    tvl1, tvl = SRS47_STEEL["Ir-192"]
    for x in range(10, 401, 10):
        assert sp.spectrum_transmission("Ir-192", "steel", x) >= tx.tvl_transmission(x, tvl1, tvl)


def test_cs137_crossover_bounds_the_iodine_review_threshold():
    """Below about 1e-3 NCRP 49's large-attenuation steel TVL for Cs-137 (53 mm) exceeds
    the point kernel's; I-131's deep transmission is carried by its 637 and 723 keV
    lines, so its steel fit asks for review from there."""
    tvl1, tvl = SRS47_STEEL["Cs-137"]
    crossing = next(x for x in range(50, 400)
                    if tx.tvl_transmission(x, tvl1, tvl) > sp.spectrum_transmission("Cs-137", "steel", x))
    crossover_t = sp.spectrum_transmission("Cs-137", "steel", crossing)
    for x in range(10, crossing, 10):
        assert sp.spectrum_transmission("Cs-137", "steel", x) >= tx.tvl_transmission(x, tvl1, tvl)
    assert _steel("I-131")["review_below_transmission"] >= crossover_t * 0.95
    for other in ("Tc-99m", "Lu-177", "F-18"):          # no line >= 600 keV
        assert _steel(other)["review_below_transmission"] == 1e-6


def test_validation_table_matches_a_fresh_derivation():
    for nuclide, row in VALIDATION["method_vs_published"].items():
        derived_tvl1 = sp.thickness_for(nuclide, "steel", 0.1)
        assert derived_tvl1 == pytest.approx(row["derived"]["TVL1_mm"], abs=0.2)


# --- the spectrum and its weights ---------------------------------------------------

@pytest.mark.parametrize("nuclide", APP_NUCLIDES)
def test_kerma_weights_sum_to_one(nuclide):
    weights = sp.kerma_weights(nuclide)
    assert sum(w for _, w in weights) == pytest.approx(1.0)
    assert all(e >= 0.1 for e, _ in weights)


@pytest.mark.parametrize("nuclide", APP_NUCLIDES)
def test_leaving_out_photons_below_100_kev_is_conservative(nuclide):
    lines = dl.photon_lines()["nuclides"][nuclide]["lines_keV_per_decay"]
    dropped = [e / 1000 for e, _ in lines if 15 <= e < 100]
    for x in (1.0, 5.0, 20.0, 60.0):
        kept = sp.spectrum_transmission(nuclide, "steel", x)
        for energy in dropped:
            assert sp.line_transmission("steel", energy, x) <= kept, (nuclide, energy, x)


@pytest.mark.parametrize("nuclide", ["I-131", "Lu-177"])
def test_ensdf_lines_agree_with_the_room_designers_table(nuclide):
    """photon_lines.json (IAEA LiveChart) and surrogate_e.PHOTON_LINES (NNDC) are two
    reads of the same ENSDF evaluation."""
    ours = {round(e, 1): y for e, y in dl.photon_lines()["nuclides"][nuclide]["lines_keV_per_decay"]}
    for energy, per_decay in sur_e.PHOTON_LINES[nuclide]:
        match = next(y for e, y in ours.items() if abs(e - energy) < 0.2)
        # 2 % on lines of at least 1 % per decay; the minor lines differ between ENSDF
        # versions (Lu-177 71.6 keV: 0.164 % in the 2019 evaluation, 0.172 % before)
        assert match == pytest.approx(per_decay, rel=0.02 if per_decay >= 0.01 else 0.06), (
            nuclide, energy)


def test_photon_lines_carry_their_source():
    data = dl.photon_lines()
    assert "www-nds.iaea.org" in data["source"]["api"]
    for entry in data["nuclides"].values():
        assert entry["ensdf_authors"] and entry["ensdf_cutoff"]


# --- engine integration --------------------------------------------------------------

def test_iodine_steel_beyond_its_validated_range_asks_for_review():
    source = src.radionuclide_point_source("I-131", 200.0, 3.0, hours_per_week=40.0)
    thin = solver.model_review_reasons(source, ba.Barrier().add("steel", 50.0))
    thick = solver.model_review_reasons(source, ba.Barrier().add("steel", 250.0))
    assert not any("validated" in r for r in thin)
    assert any("validated" in r for r in thick)


@pytest.mark.parametrize("nuclide", APP_NUCLIDES)
def test_equivalent_thickness_inverts_the_steel_fit(nuclide):
    beam = bm.Beam(kind=bm.KIND_RADIONUCLIDE, nuclide=nuclide)
    for x in (5.0, 40.0, 120.0):
        b = bm.transmission_of_layer(beam, "steel", x)
        assert ba.equivalent_thickness_mm(beam, b, "steel") == pytest.approx(x, rel=1e-6)


def test_f18_steel_wall_is_thicker_than_tg108_would_ask():
    """For the same goal the derived fit asks for at least TG-108's thickness."""
    beam = bm.Beam(kind=bm.KIND_RADIONUCLIDE, nuclide="F-18")
    for target in (1e-1, 1e-2, 1e-3, 1e-4):
        ours = ba.equivalent_thickness_mm(beam, target, "steel")
        a, b, g = TG108_IRON
        theirs = 10.0 * tx.archer_thickness_for_B(target, a, b, g)
        assert ours >= theirs


def test_steel_now_transmits_more_than_the_old_narrow_beam_estimate():
    """The change moves every steel estimate toward more dose."""
    for nuclide in APP_NUCLIDES:
        energy = dl.radionuclides()["radionuclides"][nuclide]["main_gamma_keV"] / 1000
        mono = bm.Beam(kind=bm.KIND_MONO, mono_energy_MeV=energy)
        for x in (5.0, 20.0, 80.0, 150.0):
            narrow = tx.mu_buildup_transmission(x, *bm._mono_params(mono, "steel"), 1.0)
            assert _fit(nuclide, x) > narrow, (nuclide, x)
