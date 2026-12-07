"""
test_slab_mc.py - the Monte Carlo check of mixed barriers (roadmap item 1).

* The engine (`shieldlab.physics.slab_mc`): exact uncollided part, broad >= narrow beam,
  reproducible for a seed, refuses energies its tables do not cover, K fluorescence of lead.
* Its benchmark against the ANS-6.4.3 G-P build-up factors, re-run here at small statistics
  and read back from the committed run (shieldlab/data/multilayer_mc.json).
* The committed mixed-barrier study: the equivalent-thickness envelope is never below the
  transported two-layer transmission for x rays, and the product never below it for gamma lines.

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
    t = mc.tm.load_tables({"lead": 11.35})
    mu = mc._mu(t, 0, np.array([140.5]), True)[0]
    assert mc.narrow_beam([("lead", 2.0)], [140.5], [1.0]) == pytest.approx(math.exp(-mu * 0.2), rel=1e-12)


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
def test_committed_benchmark_agrees_with_ans_643():
    rows = _results()["validation"]
    assert {r["material"] for r in rows} == {"concrete", "steel", "lead"}
    assert len(rows) >= 60
    for r in rows:
        assert abs(r["ratio"] - 1.0) <= 0.15, r


def test_committed_study_envelope_covers_every_x_ray_case():
    rows = [r for r in _results()["study"] if r["kind"] == "xray"]
    assert len(rows) >= 200
    for r in rows:
        assert r["envelope"] >= r["mc"] * (1.0 - 3.0 * r["mc_rel_se"]), r


def test_committed_study_product_understates_x_rays():
    """Why the envelope exists: the product of single-layer curves is below transport for x rays."""
    rows = [r for r in _results()["study"] if r["kind"] == "xray"]
    assert min(r["product_over_mc"] for r in rows) < 0.8


def test_committed_study_product_covers_every_gamma_case():
    rows = [r for r in _results()["study"] if r["kind"] == "gamma"]
    assert len(rows) >= 100
    for r in rows:
        assert r["product"] >= r["mc"] * (1.0 - 3.0 * r["mc_rel_se"]), r


def test_committed_study_statistics_are_tight():
    for r in _results()["study"]:
        assert r["mc_rel_se"] < 0.05, r
