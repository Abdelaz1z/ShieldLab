"""Monte Carlo check of the mixed-barrier rules (night-shift roadmap item 1).

Two parts, both written to shieldlab/data/multilayer_mc.json with their settings and seeds:

--validate  The transport engine (`shieldlab.physics.slab_mc`) against the ANS-6.4.3 G-P exposure
            build-up factors already in the repository (point isotropic source, infinite medium,
            coherent scattering excluded as in the standard): concrete, steel (vs iron) and lead,
            0.1-0.6 MeV, 1-10 mfp. Lead at 0.1 MeV is above the Pb K edge, so it also tests the
            K-fluorescence model (its build-up is mostly Pb K x-rays).

--study     Broad-beam (infinite-field) transmission of two-material barriers -- lead + gypsum,
            lead + concrete, steel + concrete, lead + steel, both orders -- for diagnostic x-ray
            spectra (Kramers, 2.5 mm Al, 60-150 kVp, as tools/validate_multilayer_envelope.py) and
            nuclear-medicine lines (F-18, Tc-99m, I-131, Lu-177: the room tier's line data). Each
            two-layer result is compared with the two analytic rules applied to the engine's OWN
            single-material curves:
              product  = T_A(a) * T_B(b)
              envelope = barriers.envelope_transmission (NCRP 147 x_pre, every layer as reference),
                         times barriers.DENSE_FIRST_XRAY_MARGIN for x rays with a denser layer in
                         front of a lighter one (the app's rule; `envelope_raw` is without it)
            so the comparison isolates the method; spectral-model differences cancel.

--study3    The same comparison for three-layer barriers: every order of three different studied
            materials and the A-B-A sandwiches in THREE_LAYER_ORDERS, each at a thin and a thick
            set of thicknesses (THREE_LAYER_SETS). Written to the "study3" rows.

Run:  python tools/mc_mixed_barriers.py --validate --study      # ~3 h on 4 cores
      python tools/mc_mixed_barriers.py --study3                  # ~3 h on 4 cores
      python tools/mc_mixed_barriers.py --envelope    # recompute the envelope columns only
      python tools/mc_mixed_barriers.py --summary                 # print the committed results

Requires numba (requirements.txt) and xraydb (requirements-dev.txt).
"""

from __future__ import annotations

import argparse
import itertools
import json
import math
import platform
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from shieldlab.physics import barriers as ba            # noqa: E402
from shieldlab.physics import buildup as bu             # noqa: E402
from shieldlab.physics import slab_mc as mc             # noqa: E402
from shieldlab.room import transport_engine as te       # noqa: E402
from tools import validate_multilayer_envelope as vme   # noqa: E402

OUT = ROOT / "shieldlab" / "data" / "multilayer_mc.json"

GP_MATERIALS = ("concrete", "steel", "lead")
GP_ENERGIES_KEV = (100, 200, 300, 500, 600)
GP_DEPTHS_MFP = (1, 2, 4, 7, 10)
GP_HISTORIES = 64_000

KVPS = (60, 80, 100, 125, 150)
NUCLIDES = ("Tc-99m", "Lu-177", "I-131", "F-18")
PAIRS = (("lead", "gypsum"), ("lead", "concrete"), ("steel", "concrete"), ("lead", "steel"))
THICKNESS_MM = {
    "xray": {"lead": (0.5, 1.0, 2.0), "gypsum": (16.0, 32.0), "concrete": (50.0, 100.0, 150.0),
             "steel": (1.0, 3.0, 6.0)},
    "gamma": {"lead": (2.0, 6.0, 12.0), "gypsum": (16.0, 32.0), "concrete": (100.0, 200.0),
              "steel": (6.0, 20.0)},
}
# Single-material curves for the envelope's inverse: log-spaced in thickness down to a narrow-beam
# transmission of 1e-10, past every equivalent depth the cases below need.
# Three-layer barriers: all 24 orders of three different materials, plus sandwiches (a thin sheet
# between two boards, or two sheets around a core). One thickness per material in each set.
_MATS = ("lead", "gypsum", "concrete", "steel")
THREE_LAYER_ORDERS = tuple(itertools.permutations(_MATS, 3)) + (
    ("gypsum", "lead", "gypsum"), ("concrete", "lead", "concrete"), ("gypsum", "steel", "gypsum"),
    ("concrete", "steel", "concrete"), ("lead", "gypsum", "lead"), ("steel", "concrete", "steel"))
THREE_LAYER_SETS = {
    "xray": ({"lead": 0.5, "gypsum": 16.0, "concrete": 50.0, "steel": 1.0},
             {"lead": 1.5, "gypsum": 32.0, "concrete": 100.0, "steel": 3.0}),
    "gamma": ({"lead": 2.0, "gypsum": 16.0, "concrete": 100.0, "steel": 6.0},
              {"lead": 6.0, "gypsum": 32.0, "concrete": 150.0, "steel": 20.0}),
}
CURVE_FLOOR = 1e-10
CURVE_POINTS = 30          # 12 hid ~1 % of the lead -> gypsum shortfall in interpolation
CURVE_HISTORIES = 64_000
CASE_FLOOR = 1e-8           # two-layer cases whose single-layer product is below this are skipped
STUDY_HISTORIES = 128_000
SEED = 20261207


# ------------------------------------------------------------------ sources
def kramers(kvp: float):
    """Kramers thick-target spectrum filtered by 2.5 mm Al, 1 keV bins (photons per bin)."""
    energy = np.arange(10.5, kvp, 1.0)
    fluence = (kvp - energy) / energy * np.exp(-vme.elam("Al", energy) * vme.AL_DENSITY_G_CM3 * vme.FILTER_AL_CM)
    return energy, fluence


def nuclide_lines(nuclide: str):
    lines = [(e, y) for e, y in te.kerma_lines(nuclide) if e >= mc.tm.E_MIN]
    return np.array([e for e, _ in lines]), np.array([y for _, y in lines])


def sources():
    out = {f"{kvp} kVp": ("xray", *kramers(kvp)) for kvp in KVPS}
    out.update({n: ("gamma", *nuclide_lines(n)) for n in NUCLIDES})
    return out


# ------------------------------------------------------------------ G-P benchmark
def validate(n: int = GP_HISTORIES) -> list[dict]:
    rows = []
    for material in GP_MATERIALS:
        medium = bu.medium_for(material)
        for energy in GP_ENERGIES_KEV:
            t0 = time.time()
            res = mc.point_buildup(material, energy, GP_DEPTHS_MFP, n=n, seed=SEED)
            for depth, r in zip(GP_DEPTHS_MFP, res):
                gp = bu.exposure_buildup(medium, energy / 1000.0, depth)[0]
                rows.append(dict(material=material, gp_medium=medium, energy_keV=energy, mfp=depth,
                                 mc=round(r.value, 5), mc_se=round(r.se, 5), gp=round(gp, 5),
                                 ratio=round(r.value / gp, 4)))
            print(f"  {material:9s} {energy:4d} keV  {time.time() - t0:5.1f} s  "
                  + "  ".join(f"{x['mfp']}:{x['ratio']:.3f}" for x in rows[-len(GP_DEPTHS_MFP):]), flush=True)
    return rows


# ------------------------------------------------------------------ mixed barriers
class Curves:
    """Single-material MC transmission curves for one source, with log-log interpolation."""

    def __init__(self, energy, fluence, materials, n=CURVE_HISTORIES):
        self.energy, self.fluence = energy, fluence
        self.grid = {}
        for m in materials:
            x_max = self._depth_for(m, CURVE_FLOOR)
            x = np.geomspace(x_max / 300.0, x_max, CURVE_POINTS)
            t = [mc.slab_transmission([(m, xi)], energy, fluence, n=n, seed=SEED).value for xi in x]
            # monotone by construction (independent runs could cross within their noise)
            self.grid[m] = (np.concatenate([[0.0], x]), np.minimum.accumulate(np.concatenate([[1.0], t])))

    def _depth_for(self, material, target):
        lo, hi = 0.0, 1.0
        while mc.narrow_beam([(material, hi)], self.energy, self.fluence) > target:
            hi *= 2.0
        for _ in range(60):
            mid = 0.5 * (lo + hi)
            lo, hi = (mid, hi) if mc.narrow_beam([(material, mid)], self.energy, self.fluence) > target else (lo, mid)
        return hi

    def single(self, material, thickness):
        x, t = self.grid[material]
        if thickness > x[-1]:
            raise ValueError("beyond the curve")
        return float(np.exp(np.interp(thickness, x, np.log(t))))

    def inverse(self, material, target):
        x, t = self.grid[material]
        if not t[-1] <= target <= 1.0:
            raise ValueError("beyond the curve")
        return float(np.interp(-math.log(target), -np.log(t), x))


def envelope_fields(kind, layers, curves, mc_value) -> dict:
    raw = ba.envelope_transmission(layers, curves.single, curves.inverse)
    env = ba.with_order_margin(raw, layers) if kind == "xray" else raw
    return dict(envelope=float(f"{env.total:.6g}"), envelope_raw=float(f"{raw.total:.6g}"),
                envelope_reference=env.reference, envelope_margin=env.order_margin,
                envelope_over_mc=round(env.total / mc_value, 4),
                envelope_raw_over_mc=round(raw.total / mc_value, 4))


def reenvelope(rows: list[dict]) -> list[dict]:
    """Recompute the envelope columns of committed study rows with fresh single-material curves."""
    by_source = sources()
    for label in dict.fromkeys(r["source"] for r in rows):
        t0 = time.time()
        kind, energy, fluence = by_source[label]
        mine = [r for r in rows if r["source"] == label]
        curves = Curves(energy, fluence, sorted({l[0] for r in mine for l in r["layers"]}))
        for r in mine:
            r.update(envelope_fields(kind, [tuple(l) for l in r["layers"]], curves, r["mc"]))
        print(f"  {label:8s} {time.time() - t0:6.1f} s  env/mc min "
              f"{min(r['envelope_over_mc'] for r in mine):.3f}", flush=True)
    return rows


def study(n: int = STUDY_HISTORIES) -> list[dict]:
    rows = []
    for label, (kind, energy, fluence) in sources().items():
        t0 = time.time()
        grid = THICKNESS_MM[kind]
        materials = sorted({m for pair in PAIRS for m in pair})
        curves = Curves(energy, fluence, materials)
        singles = {(m, x): mc.slab_transmission([(m, x)], energy, fluence, n=n, seed=SEED)
                   for m in materials for x in grid[m]}
        for a, b in PAIRS:
            for xa, xb in itertools.product(grid[a], grid[b]):
                if singles[(a, xa)].value * singles[(b, xb)].value < CASE_FLOOR:
                    continue
                for order in ((a, xa, b, xb), (b, xb, a, xa)):
                    layers = [(order[0], order[1]), (order[2], order[3])]
                    r = mc.slab_transmission(layers, energy, fluence, n=n, seed=SEED)
                    sa, sb = singles[(order[0], order[1])], singles[(order[2], order[3])]
                    product = sa.value * sb.value
                    rows.append(dict(
                        source=label, kind=kind, layers=[list(layers[0]), list(layers[1])],
                        mc=float(f"{r.value:.6g}"), mc_rel_se=round(r.rel_se, 4),
                        mc_uncollided=float(f"{r.uncollided:.6g}"),
                        single=[float(f"{sa.value:.6g}"), float(f"{sb.value:.6g}")],
                        single_rel_se=[round(sa.rel_se, 4), round(sb.rel_se, 4)],
                        product=float(f"{product:.6g}"),
                        product_over_mc=round(product / r.value, 4),
                        **envelope_fields(kind, layers, curves, r.value)))
        print(f"  {label:8s} {time.time() - t0:6.1f} s  "
              f"env/mc min {min(x['envelope_over_mc'] for x in rows if x['source'] == label):.3f}  "
              f"prod/mc min {min(x['product_over_mc'] for x in rows if x['source'] == label):.3f}", flush=True)
    return rows


def study3(n: int = STUDY_HISTORIES) -> list[dict]:
    rows = []
    for label, (kind, energy, fluence) in sources().items():
        t0 = time.time()
        curves = Curves(energy, fluence, list(_MATS))
        cache = {}

        def single(layer):
            if layer not in cache:
                cache[layer] = mc.slab_transmission([layer], energy, fluence, n=n, seed=SEED)
            return cache[layer]

        for thick in THREE_LAYER_SETS[kind]:
            for order in THREE_LAYER_ORDERS:
                layers = [(m, thick[m]) for m in order]
                singles = [single(layer) for layer in layers]
                product = math.prod(x.value for x in singles)
                if product < CASE_FLOOR:
                    continue
                r = mc.slab_transmission(layers, energy, fluence, n=n, seed=SEED)
                rows.append(dict(
                    source=label, kind=kind, layers=[list(x) for x in layers],
                    mc=float(f"{r.value:.6g}"), mc_rel_se=round(r.rel_se, 4),
                    mc_uncollided=float(f"{r.uncollided:.6g}"),
                    product=float(f"{product:.6g}"), product_over_mc=round(product / r.value, 4),
                    **envelope_fields(kind, layers, curves, r.value)))
        mine = [x for x in rows if x["source"] == label]
        print(f"  {label:8s} {time.time() - t0:6.1f} s  {len(mine)} cases  "
              f"env/mc min {min(x['envelope_over_mc'] for x in mine):.3f}  "
              f"prod/mc min {min(x['product_over_mc'] for x in mine):.3f}", flush=True)
    return rows


def summarize(data: dict) -> None:
    v = data.get("validation", [])
    if v:
        r = [x["ratio"] for x in v]
        print(f"G-P benchmark: {len(v)} points, MC/G-P {min(r):.3f}-{max(r):.3f}")
    for key in ("study", "study3"):
        _summarize_rows(key, data.get(key, []))


def _summarize_rows(key: str, s: list[dict]) -> None:
    for kind in ("xray", "gamma"):
        rows = [x for x in s if x["kind"] == kind]
        if not rows:
            continue
        env = min(rows, key=lambda x: x["envelope_over_mc"])
        prod = min(rows, key=lambda x: x["product_over_mc"])
        print(f"{key} {kind}: {len(rows)} cases")
        print(f"  envelope/MC min {env['envelope_over_mc']:.3f} ({env['source']}, {env['layers']}, "
              f"MC rel. s.e. {env['mc_rel_se']:.3f})")
        print(f"  product/MC  min {prod['product_over_mc']:.3f} ({prod['source']}, {prod['layers']})")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--validate", action="store_true")
    ap.add_argument("--study", action="store_true")
    ap.add_argument("--study3", action="store_true")
    ap.add_argument("--envelope", action="store_true")
    ap.add_argument("--summary", action="store_true")
    args = ap.parse_args(argv)
    data = json.loads(OUT.read_text()) if OUT.exists() else {}
    if args.validate or args.study:
        data["_provenance"] = data.get("_provenance", {}) | {
            "generator": "tools/mc_mixed_barriers.py",
            "engine": "shieldlab/physics/slab_mc.py",
            "cross_sections": "shieldlab/data/transport_tables.npz (room tier tables, <= 794.5 keV)",
            "reference": "ANS-6.4.3 G-P exposure build-up, shieldlab/data/buildup_gp.json (NUREG/CR-5740)",
            "seed": SEED, "python": platform.python_version(), "numpy": np.__version__,
        }
    if args.validate:
        print("G-P benchmark")
        data["validation"] = validate()
        data["_provenance"]["validation_histories"] = GP_HISTORIES
    if args.study:
        print("mixed-barrier study")
        data["study"] = study()
        data["_provenance"]["study_histories"] = STUDY_HISTORIES
        data["_provenance"]["curve_histories"] = CURVE_HISTORIES
        data["_provenance"]["xray_spectrum"] = "Kramers, 2.5 mm Al (xraydb Elam), 1 keV bins, 10.5 keV to kVp"
        data["_provenance"]["gamma_lines"] = "shieldlab.room.transport_engine.LINES (>= 10 keV)"
    if args.study3:
        print("three-layer study")
        data["study3"] = study3()
        data["_provenance"]["study3_histories"] = STUDY_HISTORIES
    if args.envelope:
        print("envelope columns")
        data["study"] = reenvelope(data["study"])
    if args.envelope or args.study:
        data["_provenance"]["curve_points"] = CURVE_POINTS
        data["_provenance"]["dense_first_xray_margin"] = ba.DENSE_FIRST_XRAY_MARGIN
    if args.validate or args.study or args.study3 or args.envelope:
        OUT.write_text(json.dumps(data, indent=1) + "\n")
    summarize(data)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
