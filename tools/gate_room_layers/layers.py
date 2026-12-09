"""GATE check of three-layer room walls (see README.md).

Build three-layer room cases, export them for GATE, and run ShieldLab's room transport on the
same geometry, materials (Geant4 compositions at their Geant4 densities) and tally spheres."""
import json, math, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np
from shieldlab.room import transport_engine as te, transport_mc as tm
from shieldlab.room.transport_materials import SIMULATED
from shieldlab.room.model import RoomDesign

RADIUS = 0.25
WALLS = {
    "thin": {"N": [("concrete", 100), ("lead", 1.0), ("gypsum", 16)],
             "E": [("gypsum", 16), ("lead", 0.5), ("gypsum", 16)],
             "S": [("concrete", 100), ("steel", 3.0), ("gypsum", 16)],
             "W": [("gypsum", 16), ("steel", 2.0), ("concrete", 100)]},
    "thick": {"N": [("concrete", 100), ("lead", 3.0), ("gypsum", 16)],
              "E": [("gypsum", 16), ("lead", 3.0), ("gypsum", 16)],
              "S": [("concrete", 150), ("steel", 10.0), ("gypsum", 16)],
              "W": [("steel", 6.0), ("concrete", 100), ("lead", 2.0)]},
}
CASES = {"Tc-99m": "thin", "Lu-177": "thin", "I-131": "thick", "F-18": "thick"}


def design(walls, nuclide):
    d = RoomDesign.default()
    d.source.isotope = nuclide
    d.room.width_m, d.room.length_m, d.room.height_m = 5.0, 4.0, 2.8
    d.source.x_m, d.source.y_m = 2.0, 1.5
    for w in d.walls:
        (w.material1, w.thickness1_mm), (w.material2, w.thickness2_mm), (w.material3, w.thickness3_mm) = walls[w.id]
        w.openings = []
    return d


def export(nuclide, n, threads, seed, path):
    d = design(WALLS[CASES[nuclide]], nuclide)
    room = te.build_room(d)
    for w in d.walls:
        assert te.wall_layers(w) == [(m, float(t)) for m, t in WALLS[CASES[nuclide]][w.id]]
    grid = np.geomspace(10, 1600, 400)
    case = dict(
        nuclide=nuclide, labels=[p.label for p in room.points],
        boxes=[[list(b.lo), list(b.hi), SIMULATED[b.material][0].split(",")[0]] for b in room.boxes],
        source=list(room.source), lines=te.kerma_lines(nuclide), points=[list(p.xyz) for p in room.points],
        radius_m=RADIUS, world_lo=list(room.world_lo), world_hi=list(room.world_hi), n=n, threads=threads,
        seed=seed, kf_energy_keV=grid.tolist(), kf_keV_cm2_g=[tm.kerma_factor(e) for e in grid],
        walls=WALLS[CASES[nuclide]],
        # 0.1 mm photon cut: a 1 m cut suppresses Pb K x rays even with de-excitation forced on
        cut_m={"gamma": 1e-4, "electron": 1.0, "positron": 1.0}, fluo=True)
    json.dump(case, open(path, "w"))
    return room


def shieldlab(nuclide, n=64 * 20000, seed=5):
    room = te.build_room(design(WALLS[CASES[nuclide]], nuclide))
    dens = {m: SIMULATED[m][1] for m in room.densities}
    mc = tm.Room(room.boxes, room.world_lo, room.world_hi, dens)
    lines = te.kerma_lines(nuclide)
    pts = [p.xyz for p in room.points]
    rad = [RADIUS] * len(pts)
    unc = mc.uncollided(room.source, lines, pts, rad, n_sample=4096)
    sc, se = mc.scattered(room.source, lines, pts, rad, n=n, seed=seed)
    return dict(labels=[p.label for p in room.points], kerma_gy=(unc + sc).tolist(), se_gy=se.tolist(),
                uncollided_gy=unc.tolist())


NUCLIDES = tuple(CASES)
OUT = ROOT / "shieldlab" / "data" / "room_three_layer_gate.json"


def compare(folder="."):
    """Merge gate_<nuclide>.json and sl_<nuclide>.json into the committed results file."""
    folder = Path(folder)
    rows = []
    for nuclide in NUCLIDES:
        case = json.load(open(folder / f"case_{nuclide}.json"))
        gate = json.load(open(folder / f"gate_{nuclide}.json"))
        sl = json.load(open(folder / f"sl_{nuclide}.json"))
        for q, label in enumerate(case["labels"]):
            g, s = gate["points"][q], sl["kerma_gy"][q]
            rows.append(dict(nuclide=nuclide, wall=label, layers=[list(x) for x in case["walls"][label.split()[1]]],
                             gate_gy=g["kerma_gy"], gate_rel_se=g["se_gy"] / g["kerma_gy"], gate_hits=g["hits"],
                             shieldlab_gy=s, shieldlab_rel_se=sl["se_gy"][q] / s,
                             shieldlab_uncollided_gy=sl["uncollided_gy"][q],
                             ratio=s / g["kerma_gy"], gate_primaries=gate["primaries"]))
    OUT.write_text(json.dumps(dict(
        _provenance=dict(
            generator="tools/gate_room_layers/layers.py",
            gate="opengate 10.1.2 (Geant4 11.4), G4EmStandardPhysics_option4, analog, fluorescence on "
                 "(de-excitation ignores cuts), photon production cut 0.1 mm, electron/positron 1 m",
            shieldlab="shieldlab/room/transport_mc.py at Geant4 densities, same boxes and spheres",
            tally=f"air sphere r = {RADIUS} m, 0.3 m beyond the outer face, 1 m high; kerma = track length x E x mu_en/rho(air)",
            room="5 x 4 x 2.8 m, 200 mm concrete slabs, source (2.0, 1.5, 1.0) m, no openings"),
        rows=rows), indent=1) + "\n")
    for r in rows:
        print(f"{r['nuclide']:7s} {r['wall']:7s} SL/GATE {r['ratio']:.3f}  GATE ±{100 * r['gate_rel_se']:.1f}%  "
              f"SL ±{100 * r['shieldlab_rel_se']:.1f}%  hits {r['gate_hits']}")


if __name__ == "__main__":
    what, nuclide = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else ".")
    if what == "compare":
        compare(nuclide)
    elif what == "export":
        export(nuclide, int(float(sys.argv[3])), int(sys.argv[4]), int(sys.argv[5]), sys.argv[6])
    else:
        json.dump(shieldlab(nuclide), open(sys.argv[3], "w"), indent=1)
