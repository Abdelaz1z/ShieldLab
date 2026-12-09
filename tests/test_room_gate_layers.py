"""The room Monte Carlo tier on layered walls against GATE 10 (Geant4 11.4).

Both results files are written by tools/gate_room_layers: the same boxes, materials (Geant4
compositions and densities), source lines and tally spheres in both codes; GATE analog, ShieldLab
with its next-event estimator; Pb K fluorescence on in both (photon cut 0.1 mm in GATE).

* room_one_two_layer_gate.json: walls of one or two layers (lead, concrete, lead + concrete,
  lead + gypsum, steel + concrete) -- the tier's original GATE check, rerun with fluorescence.
* room_three_layer_gate.json: walls of three layers.

The bar, fixed before the runs: within x2 everywhere, within 3 combined standard errors + 10 %
wherever both are precise (< 5 % s.e.), and a median deviation under 5 %.
"""
import json
import math
import statistics
from pathlib import Path

import pytest

DATA = Path(__file__).resolve().parents[1] / "shieldlab" / "data"
FILES = {"one_two": (DATA / "room_one_two_layer_gate.json", {1, 2}),
         "three": (DATA / "room_three_layer_gate.json", {3})}


def _rows(which):
    path, _ = FILES[which]
    if not path.exists():
        pytest.skip(f"no GATE results committed: {path.name}")
    return json.loads(path.read_text())["rows"]


@pytest.fixture(params=sorted(FILES))
def which(request):
    return request.param


def test_every_wall_and_four_nuclides(which):
    rows = _rows(which)
    assert {r["nuclide"] for r in rows} == {"Tc-99m", "Lu-177", "I-131", "F-18"}
    assert {len(r["layers"]) for r in rows} == FILES[which][1]
    assert len(rows) == 16


def test_within_a_factor_of_two_everywhere(which):
    for r in _rows(which):
        assert 0.5 <= r["ratio"] <= 2.0, r


def test_agrees_within_statistics_where_both_are_precise(which):
    for r in _rows(which):
        if r["gate_rel_se"] < 0.05 and r["shieldlab_rel_se"] < 0.05:
            combined = math.hypot(r["gate_rel_se"], r["shieldlab_rel_se"])
            assert abs(r["ratio"] - 1.0) <= 3 * combined + 0.10, r


def test_median_deviation_is_small(which):
    assert abs(statistics.median(r["ratio"] for r in _rows(which)) - 1.0) < 0.05


def test_lead_walls_are_checked_with_fluorescence_on(which):
    """A 1 m photon cut silently drops the Pb K x rays in Geant4; the committed runs must not."""
    path, _ = FILES[which]
    if not path.exists():
        pytest.skip(path.name)
    assert "photon production cut 0.1 mm" in json.loads(path.read_text())["_provenance"]["gate"]
