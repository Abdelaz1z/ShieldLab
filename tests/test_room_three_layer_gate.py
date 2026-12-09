"""The room Monte Carlo tier on three-layer walls against GATE 10 (Geant4 11.4).

`shieldlab/data/room_three_layer_gate.json` is written by tools/gate_room_layers: the same boxes,
materials (Geant4 compositions and densities), source lines and tally spheres in both codes; GATE
analog, ShieldLab with its next-event estimator. The tier's earlier GATE validation (one and two
layers) was within x2 everywhere with a median deviation of 0.5 %; three layers are held to the
same bar, plus agreement within 3 combined standard errors + 10 % wherever both are precise.
"""
import json
import math
import statistics
from pathlib import Path

import pytest

DATA = Path(__file__).resolve().parents[1] / "shieldlab" / "data" / "room_three_layer_gate.json"


def _rows():
    if not DATA.exists():
        pytest.skip("no GATE three-layer results committed")
    return json.loads(DATA.read_text())["rows"]


def test_every_wall_has_three_layers_and_four_nuclides():
    rows = _rows()
    assert {r["nuclide"] for r in rows} == {"Tc-99m", "Lu-177", "I-131", "F-18"}
    assert all(len(r["layers"]) == 3 for r in rows)
    assert len(rows) == 16


def test_within_a_factor_of_two_everywhere():
    for r in _rows():
        assert 0.5 <= r["ratio"] <= 2.0, r


def test_agrees_within_statistics_where_both_are_precise():
    for r in _rows():
        if r["gate_rel_se"] < 0.05 and r["shieldlab_rel_se"] < 0.05:
            combined = math.hypot(r["gate_rel_se"], r["shieldlab_rel_se"])
            assert abs(r["ratio"] - 1.0) <= 3 * combined + 0.10, r


def test_median_deviation_is_small():
    assert abs(statistics.median(r["ratio"] for r in _rows()) - 1.0) < 0.05
