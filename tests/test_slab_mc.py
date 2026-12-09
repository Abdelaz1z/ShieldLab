"""
test_slab_mc.py - the Monte Carlo check of mixed barriers (roadmap item 1).

* The engine (`shieldlab.physics.slab_mc`): exact uncollided part, broad >= narrow beam,
  reproducible for a seed, refuses energies its tables do not cover, K fluorescence of lead.
* Its benchmark against the ANS-6.4.3 G-P build-up factors, re-run here at small statistics
  and read back from the committed run (shieldlab/data/multilayer_mc.json).
* The committed mixed-barrier studies (two layers: `study`; three layers: `study3`): the app's
  rule (envelope, x-ray order margin) is never below slab transport; the product often is.

Skips the transport runs without numba. Run: python -m pytest tests/test_slab_mc.py
"""
import json
import math
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from shieldlab.physics import buildup as bu
from shieldlab.physics import barriers as ba
from shieldlab.physics import slab_mc as mc

DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                    "shieldlab", "data", "multilayer_mc.json")
needs_numba = pytest.mark.skipif(not mc.tm.available(), reason="numba not installed")


def _results():
    if not os.path.exists(DATA):
        pytest.skip("multilayer_mc.json not generated yet (tools/mc_mixed_barriers.py)")
    with open(DATA, encoding="utf-8") as fh:
        return json.load(fh)


def _spectrum(kvp=100):
    energy = np.arange(10.5, kvp, 1.0)
    return energy, (kvp - energy) / energy * np.exp(-0.5 * (100.0 / energy) ** 3)   # any hardened shape


# ------------------------------------------------------------------ engine
def test_table_range_is_the_partial_cross_section_range():
    assert 790.0 < mc.E_MAX_KEV < 800.0
    with pytest.raises(ValueError):
        mc.narrow_beam([("lead", 1.0)], [1000.0], [1.0])


def test_narrow_beam_is_exact_attenuation():
    t = mc._tables({"lead": 11.35}, False)
    mu = mc._mu(t, 0, np.array([140.5]), True)[0]
    assert mc.narrow_beam([("lead", 2.0)], [140.5], [1.0]) == pytest.approx(math.exp(-mu * 0.2), rel=1e-12)


def test_lead_attenuation_matches_nist_and_keeps_its_k_edge_sharp():
    """The shared tables put grid points at 87.0 and 88.4 keV; plain log-log interpolation would
    smear the Pb K edge over that interval and over-attenuate the Kb lines (87.2-87.6 keV)."""
    from shieldlab import data_loader as dl

    lib = dl.materials()
    nist = dict(zip(lib["energy_grid_MeV"], lib["materials"]["lead"]["mu_rho"]))   # Hubbell & Seltzer
    t = mc._tables({"lead": 1.0}, False)

    def mu(e_kev):
        return float(mc._mu(t, 0, np.array([e_kev]), True)[0])

    for e_mev in (0.08, 0.1, 0.15, 0.2, 0.3, 0.5):
        assert mu(1000 * e_mev) == pytest.approx(nist[e_mev], rel=0.02)
    below, above = mu(87.9), mu(88.1)
    assert below < mu(80.0)
    assert above / below > 3.5


def test_barite_fluorescence_is_refused_not_ignored():
    with pytest.raises(ValueError, match="not modelled"):
        mc._fluorescence_arrays(["barite_concrete"], True)


@needs_numba
def test_broad_beam_is_at_least_narrow_beam_and_reproducible():
    e, phi = _spectrum()
    layers = [("lead", 0.5), ("concrete", 50.0)]
    a = mc.slab_transmission(layers, e, phi, n=6400, n_batches=32, seed=3)
    b = mc.slab_transmission(layers, e, phi, n=6400, n_batches=32, seed=3)
    assert a.value == b.value and a.se == b.se
    assert a.uncollided == pytest.approx(mc.narrow_beam(layers, e, phi), rel=1e-12)
    assert a.value > a.uncollided


@needs_numba
def test_lead_k_fluorescence_adds_transmission_above_the_edge():
    e, phi = _spectrum(150)
    on = mc.slab_transmission([("lead", 1.0)], e, phi, n=6400, n_batches=32, seed=5)
    off = mc.slab_transmission([("lead", 1.0)], e, phi, n=6400, n_batches=32, seed=5, fluorescence=False)
    assert on.value - off.value > 3 * math.hypot(on.se, off.se)


@needs_numba
@pytest.mark.parametrize("material,energy,depth,tol", [
    ("concrete", 500, 2, 0.06), ("steel", 300, 2, 0.08), ("lead", 100, 2, 0.12)])
def test_point_source_build_up_matches_ans_643(material, energy, depth, tol):
    res = mc.point_buildup(material, energy, [depth], n=6400, n_batches=32, seed=11)[0]
    gp = bu.exposure_buildup(bu.medium_for(material), energy / 1000.0, depth)[0]
    assert res.value == pytest.approx(gp, rel=tol + 3 * res.rel_se)


# ------------------------------------------------------------------ committed run
def _part(name):
    data = _results()
    if name not in data:
        pytest.skip(f"{name} not in multilayer_mc.json yet")
    return data[name]


def test_committed_benchmark_agrees_with_ans_643():
    """Within 15 % everywhere except lead at 0.1 MeV (20 %): just above the K edge lead's
    build-up is mostly Pb K x-rays, whose depth growth goes as exp[(mu0 - mu_K) r], so at 10 mfp
    a 2 % difference in mu(K line)/mu(0.1 MeV) between cross-section libraries moves B by ~15 %.
    Up to 4 mfp, everything but that case is within 10 %."""
    rows = _part("validation")
    assert {r["material"] for r in rows} == {"concrete", "steel", "lead"}
    assert len(rows) >= 60
    for r in rows:
        k_edge_case = r["material"] == "lead" and r["energy_keV"] == 100
        assert abs(r["ratio"] - 1.0) <= (0.20 if k_edge_case else 0.15), r
        if r["mfp"] <= 4 and not k_edge_case:
            assert abs(r["ratio"] - 1.0) <= 0.10, r


def test_committed_study_order_blind_envelope_is_short_only_for_dense_first_x_rays():
    """Without the order margin the envelope is up to ~5 % below the slab MC for x rays
    through lead followed by gypsum or steel (scatter build-up behind a hardening filter).
    Every shortfall beyond 3 s.e. is a denser layer in front of a lighter one."""
    rows = [r for r in _part("study") if r["kind"] == "xray"]
    assert len(rows) >= 200
    assert min(r["envelope_raw_over_mc"] for r in rows) < 0.97      # the effect is real
    for r in rows:
        assert r["envelope_raw_over_mc"] >= 0.93, r
        if r["envelope_raw"] < r["mc"] * (1.0 - 3.0 * r["mc_rel_se"]):
            assert ba.dense_first(r["layers"]), r


def test_committed_study_margined_envelope_covers_every_x_ray_case():
    """The app's rule (envelope x DENSE_FIRST_XRAY_MARGIN when a dense layer leads)."""
    rows = [r for r in _part("study") if r["kind"] == "xray"]
    for r in rows:
        assert r["envelope_margin"] == (ba.DENSE_FIRST_XRAY_MARGIN if ba.dense_first(r["layers"]) else 1.0)
        assert r["envelope"] >= r["mc"] * (1.0 - 3.0 * r["mc_rel_se"]), r


def test_committed_study_envelope_covers_every_gamma_case():
    rows = [r for r in _part("study") if r["kind"] == "gamma"]
    assert len(rows) >= 100
    for r in rows:
        assert r["envelope"] >= r["mc"] * (1.0 - 3.0 * r["mc_rel_se"]), r


def test_committed_study_product_understates_x_rays():
    """Why the envelope exists: the product of single-layer curves is below transport for x rays."""
    rows = [r for r in _part("study") if r["kind"] == "xray"]
    assert min(r["product_over_mc"] for r in rows) < 0.8


def test_committed_study_product_of_broad_beam_curves_understates_gammas_too():
    """Multiplying single-layer broad-beam transmissions counts build-up once per
    layer and loses the cross-material part: lead 12 mm + concrete 200 mm for Lu-177
    is 0.52 of transport."""
    rows = [r for r in _part("study") if r["kind"] == "gamma"]
    assert min(r["product_over_mc"] for r in rows) < 0.8


def test_committed_study_statistics_are_tight():
    for r in _part("study"):
        assert r["mc_rel_se"] < 0.05, r


def test_committed_three_layer_study_covers_every_order_and_source():
    rows = _part("study3")
    assert len(rows) >= 450
    assert {r["source"] for r in rows} == {"60 kVp", "80 kVp", "100 kVp", "125 kVp", "150 kVp",
                                           "Tc-99m", "Lu-177", "I-131", "F-18"}
    assert all(len(r["layers"]) == 3 for r in rows)
    assert len({tuple(m for m, _ in r["layers"]) for r in rows}) == 30


def test_committed_three_layer_study_app_rule_covers_every_case():
    """The app's rule on three layers: envelope (x rays x DENSE_FIRST_XRAY_MARGIN when a dense
    layer leads) at or above slab transport in every case -- what lifts the REVIEW gate."""
    for r in _part("study3"):
        if r["kind"] == "xray":
            assert r["envelope_margin"] == (ba.DENSE_FIRST_XRAY_MARGIN if ba.dense_first(r["layers"]) else 1.0)
        assert r["envelope"] >= r["mc"] * (1.0 - 3.0 * r["mc_rel_se"]), r


def test_committed_three_layer_study_product_understates():
    rows = _part("study3")
    for kind in ("xray", "gamma"):
        assert min(r["product_over_mc"] for r in rows if r["kind"] == kind) < 0.8


def test_committed_three_layer_study_statistics_are_tight():
    for r in _part("study3"):
        assert r["mc_rel_se"] < 0.05, r
