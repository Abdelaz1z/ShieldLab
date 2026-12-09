"""Mixed-material (multilayer) barriers: the conservative equivalent-thickness envelope.

What is checked, and against what:

* The envelope is never below the old product of single-layer factors (the
  conservatism invariant), and single-material barriers are unchanged.
* X rays: against EXACT spectral attenuation of synthetic bremsstrahlung spectra
  (tools/validate_multilayer_envelope.py: Kramers (E0-E)/E, 2.5 mm Al, air-kerma
  weighted, elemental mu/rho from xraydb). The product under-states the transmitted
  kerma by 1.4x to ~100x because it ignores beam hardening; the envelope was never
  more than 0.4% below the exact value in that tool's 2,868-case scan (worst: lead
  with steel at 80 kVp) and at most 9x above it.
* Gamma rays: the product of single-layer build-up factors against
  - Kalos's two-layer formula (Z1 > Z2), as quoted in Sandev (2008) eq. 7, with
    ANS-6.4.3 G-P build-up factors, and
  - PENELOPE Monte Carlo multilayer build-up factors (Sandev 2008, Tables 1-2).
* The mixed-barrier model-review gate stays on, and the envelope is reported.
"""

from __future__ import annotations

import itertools
import math
import random

import pytest

from shieldlab.physics import barriers as ba
from shieldlab.physics import beams as bm
from shieldlab.physics import buildup as bu
from shieldlab.physics import solver
from shieldlab.physics import sources as src
from shieldlab.regulatory import limits as reg

xraydb = pytest.importorskip("xraydb")
from tools import validate_multilayer_envelope as vme

REL = 1e-9


def _diag(kvp=100, component="secondary"):
    return bm.Beam(kind=bm.KIND_DIAGNOSTIC, component=component, kvp=kvp)


# ---------------------------------------------------------------------------
# invariant: envelope >= product; single-material unchanged
# ---------------------------------------------------------------------------

def _beams():
    return [
        _diag(60), _diag(100), _diag(125, "primary"), _diag(150),
        bm.Beam(kind=bm.KIND_MEGAVOLTAGE, mv_energy="6 MV"),
        bm.Beam(kind=bm.KIND_RADIONUCLIDE, nuclide="F-18"),
        bm.Beam(kind=bm.KIND_RADIONUCLIDE, nuclide="I-131"),
        bm.Beam(kind=bm.KIND_RADIONUCLIDE, nuclide="Tc-99m"),
        bm.Beam(kind=bm.KIND_MONO, mono_energy_MeV=0.662),
        bm.Beam(kind=bm.KIND_MONO, mono_energy_MeV=1.25),
    ]


THICKNESS = {"lead": (0.5, 2.0, 6.0), "concrete": (50.0, 150.0, 300.0),
             "steel": (2.0, 10.0, 40.0), "gypsum": (16.0, 32.0),
             "water": (100.0, 300.0), "plate_glass": (10.0, 20.0),
             "barite_concrete": (50.0, 100.0)}


@pytest.mark.parametrize("beam", _beams(), ids=lambda b: f"{b.kind}-{b.kvp or b.mv_energy or b.nuclide or b.mono_energy_MeV}")
def test_envelope_never_below_the_product(beam):
    usable = [m for m in THICKNESS if bm.data_path(beam, m)]
    assert len(usable) >= 2
    rng = random.Random(f"{beam}")
    checked = 0
    for a, b in itertools.permutations(usable, 2):
        for ta, tb in itertools.product(THICKNESS[a], THICKNESS[b]):
            if rng.random() > 0.5:
                continue
            result = ba.Barrier().add(a, ta).add(b, tb).transmission_details(beam)
            assert result.total >= result.product * (1 - REL)
            assert result.total <= 1.0
            checked += 1
    assert checked > 5


@pytest.mark.parametrize("beam", _beams()[:6], ids=str)
def test_single_material_barrier_is_unchanged(beam):
    for material in ("lead", "concrete", "steel"):
        if not bm.data_path(beam, material):
            continue
        for thickness in THICKNESS[material]:
            single = bm.transmission_of_layer(beam, material, thickness)
            result = ba.Barrier().add(material, thickness).transmission_details(beam)
            assert result.total == single == result.product
            assert result.reference is None
            # split courses of one material are fused first, so also unchanged
            split = ba.Barrier().add(material, thickness / 2).add(material, thickness / 2)
            assert split.transmission(beam) == pytest.approx(single, rel=1e-12)


def test_pure_exponential_data_give_the_product():
    """TVL-only (megavoltage) curves are exponential beyond TVL1: no hardening term."""
    beam = bm.Beam(kind=bm.KIND_MEGAVOLTAGE, mv_energy="6 MV")
    result = ba.Barrier().add("concrete", 1000).add("lead", 50).add("steel", 100) \
        .transmission_details(beam)
    assert result.total == pytest.approx(result.product, rel=1e-6)


def test_envelope_is_order_blind_but_dense_first_x_rays_get_the_margin():
    """The equivalent-thickness envelope ignores layer order. Transport does not: a slab
    Monte Carlo puts lead -> gypsum up to 4.9 % above the envelope (multilayer_mc.json),
    so for x rays a dense layer in front of a lighter one carries DENSE_FIRST_XRAY_MARGIN."""
    beam = _diag(100)
    light_first = ba.Barrier().add("gypsum", 16).add("lead", 1).transmission_details(beam)
    dense_first = ba.Barrier().add("lead", 1).add("gypsum", 16).transmission_details(beam)
    assert light_first.order_margin == 1.0
    assert dense_first.order_margin == ba.DENSE_FIRST_XRAY_MARGIN > 1.0
    assert dense_first.total == pytest.approx(light_first.total * ba.DENSE_FIRST_XRAY_MARGIN,
                                              rel=1e-9)


def test_order_margin_is_x_ray_only():
    for beam in (bm.Beam(kind=bm.KIND_MEGAVOLTAGE, mv_energy="6 MV"),
                 bm.Beam(kind=bm.KIND_RADIONUCLIDE, nuclide="Tc-99m")):
        result = ba.Barrier().add("lead", 2).add("concrete", 100).transmission_details(beam)
        assert result.order_margin == 1.0


def test_diagnostic_mixed_barrier_is_raised_for_hardening():
    """Lead in front of concrete: the hardened beam crosses the concrete on the flat part."""
    result = ba.Barrier().add("lead", 1).add("concrete", 100).transmission_details(_diag(100))
    assert result.reference is not None
    assert result.envelope_factor > 2.0


# ---------------------------------------------------------------------------
# X rays: synthetic-spectrum validation of the method itself
# ---------------------------------------------------------------------------

_Synthetic = vme.Synthetic


SYNTH_THICKNESS = {"lead": (0.5, 1.0, 2.0), "concrete": (50.0, 100.0),
                   "gypsum": (16.0, 32.0), "steel": (1.0, 3.0), "plate_glass": (10.0, 20.0)}
SYNTH_PAIRS = [("lead", "concrete"), ("concrete", "lead"), ("gypsum", "lead"),
               ("steel", "concrete"), ("plate_glass", "lead"), ("lead", "steel"),
               ("gypsum", "concrete")]


@pytest.mark.parametrize("kvp", [60, 80, 100, 125, 150])
def test_envelope_tracks_exact_spectral_attenuation(kvp):
    model = _Synthetic(kvp, SYNTH_THICKNESS)
    worst_envelope, worst_product = math.inf, math.inf
    for a, b in SYNTH_PAIRS:
        for ta, tb in itertools.product(SYNTH_THICKNESS[a], SYNTH_THICKNESS[b]):
            layers = [(a, ta), (b, tb)]
            exact = model.exact(layers)
            result = ba.envelope_transmission(layers, model.single, model.inverse)
            # the old product is optimistic: it misses beam hardening
            assert result.product <= exact * (1 + REL)
            worst_product = min(worst_product, result.product / exact)
            worst_envelope = min(worst_envelope, result.total / exact)
    # the envelope sits at or above the exact value (0.4% tolerance: lead + steel,
    # two photoelectric absorbers of similar spectral shape, at 80 kVp)
    assert worst_envelope >= 0.995
    # ... and the product really was the problem being fixed
    assert worst_product < 0.5


def test_three_layer_sandwich_tracks_exact():
    model = _Synthetic(100, SYNTH_THICKNESS)
    for gyp, lead in itertools.product((16.0, 32.0), (0.5, 1.0, 2.0)):
        layers = [("gypsum", gyp), ("lead", lead), ("gypsum", gyp)]
        exact = model.exact(layers)
        result = ba.envelope_transmission(
            [("gypsum", 2 * gyp), ("lead", lead)], model.single, model.inverse)
        assert result.total >= exact * 0.995
        assert result.product <= exact * (1 + REL)


# ---------------------------------------------------------------------------
# Gamma rays: the product against published multilayer build-up
# ---------------------------------------------------------------------------

def _gp(medium, energy, mfp):
    return bu.exposure_buildup(medium, energy, mfp)[0]


@pytest.mark.parametrize("second", ["water", "concrete", "iron"])
def test_product_of_buildups_bounds_kalos_two_layer_formula(second):
    """Kalos (Z1 > Z2): B = B2(l2) + [(B1(l1)-1)/(B2(l1)-1)] [B2(l1+l2) - B2(l2)].

    Applied with ANS-6.4.3 G-P build-up factors (lead in front), over Kalos's stated
    0.5-20 MeV range. The product B1(l1) B2(l2) is never below it.
    """
    for energy in (0.5, 0.8, 1.0, 1.5, 2.0, 3.0, 5.0, 8.0, 10.0, 15.0):
        for l1, l2 in itertools.product((0.5, 1, 2, 3, 5, 10), (0.5, 1, 2, 3, 5, 10, 20)):
            b1_l1 = _gp("lead", energy, l1)
            b2_l1, b2_l2 = _gp(second, energy, l1), _gp(second, energy, l2)
            b2_sum = _gp(second, energy, l1 + l2)
            kalos = b2_l2 + (b1_l1 - 1) / (b2_l1 - 1) * (b2_sum - b2_l2)
            assert b1_l1 * b2_l2 >= kalos * (1 - REL), (energy, l1, l2)


# Sandev T., "Monte Carlo simulation of buildup factors for single and multi-layer
# shields by using PENELOPE code", Proc. 2nd Conf. Medical Physics and Biomedical
# Engineering (Skopje, 2008), INIS record 61fvm-gfc14, Table 1 (point isotropic,
# 3 MeV, exposure B_r) and Table 2 (pencil beam, 1 MeV, absorbed dose B_a).
SANDEV_POINT_3MEV = {"Pb1": 1.39, "W1": 1.58, "Pb1+W1": 2.00, "W1+Pb1": 1.92}
SANDEV_PENCIL_1MEV = {
    "Pb1": 1.38, "Pb2": 1.62, "Fe1": 1.62, "W1": 1.67, "W2": 2.33, "W3": 3.04,
    "Pb1+W1": 2.03, "W1+Pb1": 1.75, "Pb1+W2": 2.74, "Pb1+W3": 3.54, "Pb2+W3": 3.95,
    "Pb1+Fe1+W1": 2.70, "Pb1+Fe1+W3": 4.39,
}


@pytest.mark.parametrize("table", [SANDEV_POINT_3MEV, SANDEV_PENCIL_1MEV],
                         ids=["point-3MeV", "pencil-1MeV"])
def test_product_rule_is_conservative_against_monte_carlo(table):
    """Published multilayer B is at most the product of the published single-layer B."""
    for key, multilayer in table.items():
        parts = key.split("+")
        if len(parts) < 2:
            continue
        product = math.prod(table[p] for p in parts)
        assert product >= multilayer, key


def test_gp_product_is_conservative_against_monte_carlo_point_source():
    """Our own ANS-6.4.3 factors, multiplied, bound the PENELOPE lead+water result."""
    product = _gp("lead", 3.0, 1.0) * _gp("water", 3.0, 1.0)
    assert product >= SANDEV_POINT_3MEV["Pb1+W1"]
    assert product >= SANDEV_POINT_3MEV["W1+Pb1"]


def test_gamma_envelope_reduces_to_the_product():
    """Build-up shoulders bend the other way, so the product is the larger term."""
    for nuclide in ("F-18", "I-131", "Tc-99m"):
        beam = bm.Beam(kind=bm.KIND_RADIONUCLIDE, nuclide=nuclide)
        result = ba.Barrier().add("lead", 5).add("concrete", 150).transmission_details(beam)
        assert result.total == pytest.approx(result.product, rel=1e-6)


# ---------------------------------------------------------------------------
# solver / design integration
# ---------------------------------------------------------------------------

def _evaluate(barrier, kvp=100):
    beam = _diag(kvp)
    source = src.SourceTerm("diagnostic", "mGy/week", "week",
                            [src.Component("secondary", 1.0, beam)])
    return solver.evaluate(source, barrier, reg.design_goal("NCRP", "uncontrolled"))


def test_mc_validated_mixed_barrier_needs_no_model_review_but_reports_the_envelope():
    """Lead + concrete at 100 kVp is inside the slab-MC study: the gate is lifted."""
    evaluation = _evaluate(ba.Barrier().add("lead", 1).add("concrete", 100))
    reasons = " ".join(evaluation.verdict.review_reasons)
    assert "Mixed-material" not in reasons
    assert any("multilayer envelope" in note for note in evaluation.notes)


@pytest.mark.parametrize("barrier", [
    ba.Barrier().add("concrete", 100).add("lead", 1).add("gypsum", 16),
    ba.Barrier().add("gypsum", 16).add("lead", 0.5).add("gypsum", 16),
    ba.Barrier().add("steel", 2).add("concrete", 100).add("lead", 1),
])
def test_three_layer_barrier_inside_the_mc_study_needs_no_model_review(barrier):
    """495 three-layer slab-MC cases, all at or above transport (owner decision 2026-12-10)."""
    evaluation = _evaluate(barrier)
    assert "Mixed-material" not in " ".join(evaluation.verdict.review_reasons)
    assert any("multilayer envelope" in note for note in evaluation.notes)


@pytest.mark.parametrize("barrier, kvp", [
    (ba.Barrier().add("concrete", 100).add("lead", 1).add("gypsum", 16), 50),  # kVp not studied
    (ba.Barrier().add("concrete", 100).add("lead", 1).add("plate_glass", 6), 100),  # glass
])
def test_three_layer_barrier_outside_the_mc_study_still_needs_model_review(barrier, kvp):
    reasons = " ".join(_evaluate(barrier, kvp).verdict.review_reasons)
    assert "Mixed-material" in reasons


@pytest.mark.parametrize("barrier, kvp", [
    (ba.Barrier().add("lead", 1).add("plate_glass", 10), 100),               # material not studied
    (ba.Barrier().add("lead", 1).add("concrete", 100).add("steel", 2).add("gypsum", 16), 100),  # four layers
    (ba.Barrier().add("lead", 1).add("concrete", 100), 50),                  # kVp not studied
])
def test_mixed_barrier_outside_the_mc_study_still_needs_model_review(barrier, kvp):
    evaluation = _evaluate(barrier, kvp)
    reasons = " ".join(evaluation.verdict.review_reasons)
    assert "Mixed-material" in reasons
    assert "equivalent-thickness envelope" in reasons
    assert not evaluation.verdict.acceptable


def test_mammography_and_megavoltage_mixed_barriers_still_need_model_review():
    for beam in (bm.Beam(kind=bm.KIND_DIAGNOSTIC, distribution="mammography"),
                 bm.Beam(kind=bm.KIND_MEGAVOLTAGE, mv_energy="6 MV")):
        source = src.SourceTerm("x", "mGy/week", "week", [src.Component("primary", 1.0, beam)])
        reasons = solver.model_review_reasons(source, ba.Barrier().add("lead", 1).add("concrete", 100))
        assert any("Mixed-material" in r for r in reasons)


def test_single_material_evaluation_has_no_envelope_note():
    evaluation = _evaluate(ba.Barrier().add("concrete", 200))
    assert not any("multilayer envelope" in note for note in evaluation.notes)


def test_mixed_dose_uses_the_envelope_not_the_product():
    barrier = ba.Barrier().add("lead", 1).add("concrete", 100)
    details = barrier.transmission_details(_diag(100))
    old = _evaluate(ba.Barrier().add("lead", 1))      # same source, known scaling
    evaluation = _evaluate(barrier)
    t_lead = ba.Barrier().add("lead", 1).transmission(_diag(100))
    assert details.total > details.product
    assert evaluation.transmitted_total == pytest.approx(
        old.transmitted_total / t_lead * details.total, rel=1e-9)


def test_required_lead_grows_for_a_mixed_barrier():
    """The envelope can only raise the lead thickness needed behind a fixed concrete."""
    beam = _diag(100)
    target = 1e-4
    concrete = 100.0

    def needed(use_envelope):
        lo, hi = 0.0, 20.0
        for _ in range(60):
            mid = 0.5 * (lo + hi)
            barrier = ba.Barrier().add("concrete", concrete).add("lead", mid)
            value = (barrier.transmission(beam) if use_envelope
                     else barrier.transmission_details(beam).product)
            lo, hi = (mid, hi) if value > target else (lo, mid)
        return hi

    assert needed(True) > needed(False)
