"""
test_transport_engine.py - the Monte Carlo room tier: the 3D room it builds from a design, and its
transport (deterministic for a design and a seed). Skips the transport checks without numba.
Run: py -3.11 -m pytest tests/test_transport_engine.py
"""
import itertools
import math
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from shieldlab.room import transport_engine as te
from shieldlab.room.model import Opening, RoomDesign


def _design():
    d = RoomDesign.default()
    d.room.width_m, d.room.length_m, d.room.height_m = 5.0, 4.0, 2.8
    d.source.x_m, d.source.y_m = 2.0, 1.5
    for w in d.walls:
        w.thickness1_mm = 200.0
    d.wall("N").material2, d.wall("N").thickness2_mm = "lead", 4.0
    d.wall("E").openings.append(Opening(kind="door", center_along_wall_m=2.5, width_m=1.0, lead_equiv_mm=2.0))
    d.wall("S").openings.append(Opening(kind="window", center_along_wall_m=1.0, width_m=1.2, lead_equiv_mm=3.0))
    d.wall("W").openings.append(Opening(kind="duct", center_along_wall_m=2.0, radius_mm=50))
    return d


def _overlap(a, b) -> float:
    return math.prod(max(0.0, min(a.hi[k], b.hi[k]) - max(a.lo[k], b.lo[k])) for k in range(3))


def test_boxes_do_not_overlap():
    room = te.build_room(_design())
    for a, b in itertools.combinations(room.boxes, 2):
        assert _overlap(a, b) < 1e-12, (a, b)


def test_walls_close_the_room():
    """Every ray from the source to a point outside passes through material: the wall boxes
    cover each wall's whole face, less its openings, and the slabs cover the corners."""
    d = _design()
    room = te.build_room(d)
    volume = {m: 0.0 for m in room.densities}
    for b in room.boxes:
        volume[b.material] += math.prod(h - l for l, h in zip(b.lo, b.hi))
    r = d.room
    t = {"N": 0.204, "E": 0.2, "S": 0.2, "W": 0.2}
    walls = ((r.width_m + t["E"] + t["W"]) * (t["N"] + t["S"]) + r.length_m * (t["E"] + t["W"])) * r.height_m
    door = 1.0 * 2.1 * 0.2
    window = 1.2 * 1.2 * 0.2
    lead_in_n = (r.width_m + t["E"] + t["W"]) * 0.004 * r.height_m
    slabs = 2 * (r.width_m + t["E"] + t["W"]) * (r.length_m + t["N"] + t["S"]) * te.SLAB_M
    assert volume["concrete"] == pytest.approx(walls - lead_in_n - door - window + slabs, rel=1e-9)
    assert volume["lead"] == pytest.approx(lead_in_n + 1.0 * 2.1 * 0.002 + 1.2 * 1.2 * 0.003, rel=1e-9)


def test_points_beyond_the_outer_face_at_source_height():
    room = te.build_room(_design())
    pts = {p.label: p.xyz for p in room.points}
    assert pts["Wall N"] == pytest.approx((2.0, 4.0 + 0.204 + 0.3, 1.0))
    assert pts["Wall S"] == pytest.approx((2.0, -0.5, 1.0))
    assert pts["Wall E · door"] == pytest.approx((5.5, 2.5, 1.0))
    assert pts["Wall S · window"] == pytest.approx((1.0, -0.5, 1.0))
    assert "Wall W · duct" not in pts


def test_layer_override_changes_only_that_wall():
    d = _design()
    room = te.build_room(d, {"S": [("lead", 5.0)]})
    pts = {p.label: p.xyz for p in room.points}
    assert pts["Wall S"][1] == pytest.approx(-0.305)
    assert pts["Wall N"][1] == pytest.approx(4.504)


def test_densities_are_the_products():
    room = te.build_room(_design())
    assert room.densities == {"concrete": 2.35, "lead": 11.35}


needs_numba = pytest.mark.skipif(not te.available(), reason="numba or transport tables missing")


@needs_numba
def test_transport_is_deterministic_and_sane(monkeypatch):
    monkeypatch.setattr(te, "MAX_HISTORIES", 2 * 64 * 160)
    monkeypatch.setattr(te, "CHUNK", 64 * 160)
    d = _design()
    first, kerma = te.TransportEngine(d).evaluate_all()
    second, _ = te.TransportEngine(d).evaluate_all()
    assert [r.dose_mSv_wk for r in first] == [r.dose_mSv_wk for r in second]
    by = {r.label: r for r in first}
    assert by["Wall W · duct"].dose_mSv_wk is None
    assert kerma.histories == 2 * 64 * 160
    # 4 mm lead on N transmits less than the bare 200 mm concrete on S at a similar distance
    assert by["Wall N"].B_achieved < by["Wall S"].B_achieved
    for r in first:
        if r.dose_mSv_wk is not None:
            assert 0.0 < r.B_achieved < 1.5


@needs_numba
def test_free_air_kerma_matches_an_empty_room():
    """No barrier: the transported kerma at 2 m equals the inverse square (air only)."""
    d = RoomDesign.default()
    d.room.width_m, d.room.length_m, d.room.height_m = 40.0, 40.0, 40.0
    d.source.x_m = d.source.y_m = 20.0
    for w in d.walls:
        w.thickness1_mm = 0.0
    room = te.build_room(d)
    room.boxes = []
    room.points = [te.TallyPoint("p", (22.0, 20.0, 1.0))]
    kerma = te.transport(room, "F-18")
    assert kerma.total_gy[0] / te.free_air_gy("F-18", 2.0) == pytest.approx(1.0, abs=0.02)


def test_photoabsorption_keeps_the_pb_k_edge_sharp():
    """The partial tables are 1.6 %-spaced (87.03 and 88.43 keV around the Pb K edge at 88.0 keV).
    Interpolating across the edge over-absorbed photons just below it; mu_pe must fall up to the
    edge and jump there (jump ratio ~4.7)."""
    from shieldlab.room import transport_mc as tm
    t = tm.load_tables({"air": 0.00120479, "lead": 11.35})

    def mu_pe(e):
        i, f = tm._eidx(e)
        return math.exp(tm._log_pe(t["l_pe"], t["edges"], 1, i, f, e))

    assert t["edges"][1].max() == pytest.approx(88.0045, abs=1e-3)
    assert mu_pe(87.9) < mu_pe(87.1) < mu_pe(86.9)
    assert mu_pe(88.1) / mu_pe(87.9) > 3.5
    assert mu_pe(88.1) > mu_pe(88.3) > mu_pe(88.6)
    assert not t["edges"][0].any()                 # air: no edge in range


def test_three_layer_wall_is_built_whole():
    """Every declared layer is transported, inner face first; the point sits beyond all of them."""
    d = _design()
    d.wall("N").material3, d.wall("N").thickness3_mm = "gypsum", 16.0
    room = te.build_room(d)
    assert te.wall_layers(d.wall("N")) == [("concrete", 200.0), ("lead", 4.0), ("gypsum", 16.0)]
    pts = {p.label: p.xyz for p in room.points}
    assert pts["Wall N"][1] == pytest.approx(4.0 + 0.220 + 0.3)
    gypsum = [b for b in room.boxes if b.material == "gypsum"]
    assert gypsum and all(b.lo[1] == pytest.approx(4.204) and b.hi[1] == pytest.approx(4.220)
                          for b in gypsum)
    assert room.densities["gypsum"] == pytest.approx(0.8)


def test_third_layer_counts_only_behind_a_second():
    d = _design()
    d.wall("S").material3, d.wall("S").thickness3_mm = "gypsum", 16.0      # S has no second layer
    assert te.wall_layers(d.wall("S")) == [("concrete", 200.0)]


def test_walls_without_transport_data_are_named():
    d = _design()
    assert te.untransportable_walls(d) == {}
    d.wall("N").material3, d.wall("N").thickness3_mm = "wood", 20.0
    assert te.untransportable_walls(d) == {"N": ["wood"]}
    assert te.untransportable_walls(d, {"N": [("lead", 5.0)]}) == {}       # Design mode rebuilds N


@needs_numba
def test_a_third_layer_lowers_the_transported_dose(monkeypatch):
    monkeypatch.setattr(te, "MAX_HISTORIES", 64 * 160)
    monkeypatch.setattr(te, "CHUNK", 64 * 160)
    d = _design()
    two = {r.label: r for r in te.TransportEngine(d).evaluate_all()[0]}
    d.wall("N").material3, d.wall("N").thickness3_mm = "steel", 10.0
    three = {r.label: r for r in te.TransportEngine(d).evaluate_all()[0]}
    assert three["Wall N"].B_achieved < 0.8 * two["Wall N"].B_achieved


def test_lead_k_fluorescence_data_is_loaded():
    """Pb K x rays (xraydb via data/k_fluorescence.json): edge 88.0 keV, P_K * omega_K = 0.771."""
    from shieldlab.room import transport_mc as tm
    edge, yld, fe, fcdf = tm.fluorescence_arrays(["air", "lead", "concrete"])
    assert edge[1] == pytest.approx(88.005, abs=1e-3)
    assert yld[1] == pytest.approx((4.731 - 1) / 4.731 * 0.977791, rel=1e-6)
    assert fe[1, 0] == pytest.approx(74.97) and fcdf[1, -1] == 1.0
    assert math.isinf(edge[0]) and math.isinf(edge[2]) and yld[0] == yld[2] == 0.0
    assert tm.fluorescence_arrays(["lead"], enabled=False)[1][0] == 0.0
