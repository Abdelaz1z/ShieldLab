"""Validate the multilayer equivalent-thickness envelope against exact spectral attenuation.

The product of single-layer broad-beam factors ignores beam hardening: every layer
restarts on the steep, soft part of its curve. This script measures that error, and
the envelope's, in a model where the exact answer is known:

* spectrum   : Kramers thick-target bremsstrahlung, photons/keV ~ (E0 - E)/E, on
               1 keV bins from 10 keV to the kVp, filtered by 2.5 mm Al;
* weighting  : air kerma, E * (mu_en/rho)_air (NIST, NISTIR 5632 Table 4);
* attenuation: narrow beam, exp(-sum mu_i t_i), elemental mu/rho from xraydb (Elam)
               combined by the mixture rule with the compositions in build_mu_rho.py.

In this model the exact two-layer transmission is computed directly, the single-
material curves are exact, and `barriers.envelope_transmission` is applied to those
curves. It is a test of the METHOD (spectral hardening), not of NCRP 147 data or of
scatter between layers.

Run:  python tools/validate_multilayer_envelope.py         # full scan, prints worst cases

Requires numpy and xraydb (requirements-dev.txt).
"""

from __future__ import annotations

import itertools
import sys
import warnings
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from shieldlab import data_loader as dl
from shieldlab.physics import barriers as ba
from tools import build_mu_rho as bmr

# NIST mass energy-absorption coefficients of dry air (near sea level), cm^2/g,
# Hubbell & Seltzer, NISTIR 5632, Table 4.
AIR_MU_EN = [(10, 4.742), (15, 1.334), (20, 0.5389), (30, 0.1537), (40, 0.06833),
             (50, 0.04098), (60, 0.03041), (80, 0.02407), (100, 0.02325), (150, 0.02496)]

AL_DENSITY_G_CM3 = 2.699
FILTER_AL_CM = 0.25

SCAN_KVP = (50, 60, 70, 80, 90, 100, 110, 125, 140, 150)
SCAN_THICKNESS_MM = {"lead": (0.25, 0.5, 1, 2, 3), "concrete": (25, 50, 100, 200),
                     "gypsum": (8, 16, 32), "steel": (0.5, 1, 3, 6),
                     "plate_glass": (5, 10, 20)}


def air_mu_en(energy_keV):
    xs = np.log([e for e, _ in AIR_MU_EN])
    ys = np.log([v for _, v in AIR_MU_EN])
    return np.exp(np.interp(np.log(energy_keV), xs, ys))


def compositions() -> dict:
    comp = bmr.compositions()
    comp["lead"] = {"Pb": 1.0}
    comp["steel"] = {"Fe": 1.0}
    comp["concrete"] = bmr._normalise(bmr.VERIFY_AGAINST["concrete"])
    return comp


def elam(element: str, energy_keV):
    import xraydb

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return np.asarray(xraydb.mu_elam(element, energy_keV * 1e3))


class Synthetic:
    """Exact narrow-beam attenuation of one synthetic, air-kerma-weighted spectrum."""

    def __init__(self, kvp: float, materials):
        energy = np.arange(10.5, kvp, 1.0)
        filtered = np.exp(-elam("Al", energy) * AL_DENSITY_G_CM3 * FILTER_AL_CM)
        fluence = (kvp - energy) / energy * filtered
        kerma = fluence * energy * air_mu_en(energy)
        self.weights = kerma / kerma.sum()
        comps = compositions()
        library = dl.materials()["materials"]
        self.mu = {}
        for m in materials:
            density = library[m]["density_kg_m3"] / 1000.0          # g/cm^3
            mu_rho = sum(w * elam(el, energy) for el, w in comps[m].items())
            self.mu[m] = mu_rho * density / 10.0                      # per mm

    def exact(self, layers) -> float:
        total = sum(self.mu[m] * t for m, t in layers)
        return float(np.dot(self.weights, np.exp(-total)))

    def single(self, material: str, thickness: float) -> float:
        return self.exact([(material, thickness)])

    def inverse(self, material: str, target: float) -> float:
        lo, hi = 0.0, 1.0
        while self.single(material, hi) > target:
            hi *= 2.0
        for _ in range(90):
            mid = 0.5 * (lo + hi)
            lo, hi = (mid, hi) if self.single(material, mid) > target else (lo, mid)
        return 0.5 * (lo + hi)

    def envelope(self, layers):
        return ba.envelope_transmission(layers, self.single, self.inverse)


def scan():
    rows = []
    for kvp in SCAN_KVP:
        model = Synthetic(kvp, SCAN_THICKNESS_MM)
        for a, b in itertools.permutations(SCAN_THICKNESS_MM, 2):
            for ta, tb in itertools.product(SCAN_THICKNESS_MM[a], SCAN_THICKNESS_MM[b]):
                layers = [(a, ta), (b, tb)]
                exact = model.exact(layers)
                if exact < 1e-12:
                    continue
                r = model.envelope(layers)
                rows.append((kvp, a, ta, b, tb, r.product / exact, r.total / exact))
        for gyp, lead in itertools.product((8, 16), (0.5, 1, 2)):
            exact = model.exact([("gypsum", 2 * gyp), ("lead", lead)])
            r = model.envelope([("gypsum", 2 * gyp), ("lead", lead)])
            rows.append((kvp, "gypsum|lead|gypsum", gyp, "lead", lead,
                         r.product / exact, r.total / exact))
    return rows


def main() -> int:
    rows = scan()
    product = sorted(rows, key=lambda r: r[5])
    envelope = sorted(rows, key=lambda r: r[6])
    print(f"cases: {len(rows)}")
    print(f"product/exact : min {product[0][5]:.4f}  max {product[-1][5]:.4f}")
    print(f"envelope/exact: min {envelope[0][6]:.4f}  max {envelope[-1][6]:.4f}")
    print("lowest envelope/exact:")
    for r in envelope[:5]:
        print("  ", r)
    print("lowest product/exact:")
    for r in product[:5]:
        print("  ", r)
    return 0 if product[-1][5] <= 1 + 1e-9 and envelope[0][6] >= 0.995 else 1


if __name__ == "__main__":
    raise SystemExit(main())
