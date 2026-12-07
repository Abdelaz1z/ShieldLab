"""
spectra.py
==========
Broad-beam transmission of a radionuclide's whole photon SPECTRUM through one
material, from first principles: each emission line is carried through the
ANS-6.4.3 point kernel (buildup.py) and the lines are summed with their share of
the unshielded air kerma.

    T(x) = sum_i w_i T_i(x) / sum_i w_i,    w_i = y_i E_i (mu_en/rho)_air(E_i)

y_i photons per decay (photon_lines.json, ENSDF via the IAEA LiveChart), E_i the line
energy and (mu_en/rho)_air the NIST mass energy-absorption coefficient of dry air, so
w_i is the air kerma line i delivers unshielded. T_i is the point-kernel transmission
of the material at E_i (beams.transmission_of_layer on a mono-energetic beam).

Only lines of at least MIN_LINE_KEV are kept and the weights renormalised. Through
steel every photon below 100 keV (K x-rays, I-131's 80 keV and Lu-177's 72 keV
gammas) transmits less than any kept line at every depth, so leaving them out raises
T: the estimate stays conservative. tests/test_steel_radionuclide.py checks that.

This module is used by tools/derive_steel_tvl.py to derive steel's broad-beam fits
and by the tests that check those fits; the runtime engine uses the fits, not this.
"""

from __future__ import annotations

import math
from typing import List, Tuple

from .. import data_loader as dl
from . import beams as bm

MIN_LINE_KEV = 100.0

# Mass energy-absorption coefficient of dry air, cm2/g (Hubbell & Seltzer, NIST X-ray
# mass attenuation coefficients, Table 4: https://physics.nist.gov/PhysRefData/XrayMassCoef/ComTab/air.html).
AIR_MU_EN_RHO = (
    (0.08, 0.02407), (0.10, 0.02325), (0.15, 0.02496), (0.20, 0.02672), (0.30, 0.02872),
    (0.40, 0.02949), (0.50, 0.02966), (0.60, 0.02953), (0.80, 0.02882), (1.00, 0.02789),
    (1.25, 0.02666), (1.50, 0.02547), (2.00, 0.02345), (3.00, 0.02057),
)


def air_mu_en_rho(energy_MeV: float) -> float:
    """Log-log interpolation in the NIST table above (no extrapolation)."""
    grid = [e for e, _ in AIR_MU_EN_RHO]
    if not grid[0] <= energy_MeV <= grid[-1]:
        raise ValueError(f"{energy_MeV} MeV is outside the air mu_en/rho table.")
    for (e0, m0), (e1, m1) in zip(AIR_MU_EN_RHO, AIR_MU_EN_RHO[1:]):
        if e0 <= energy_MeV <= e1:
            f = math.log(energy_MeV / e0) / math.log(e1 / e0)
            return math.exp(math.log(m0) + f * (math.log(m1) - math.log(m0)))
    raise AssertionError("unreachable")


def kerma_weights(nuclide: str, min_keV: float = MIN_LINE_KEV) -> List[Tuple[float, float]]:
    """(energy MeV, weight) of the lines kept, weights summing to 1."""
    entry = dl.photon_lines()["nuclides"].get(nuclide)
    if entry is None:
        raise ValueError(f"No photon line data for {nuclide!r} in photon_lines.json.")
    kept = [(e / 1000.0, y) for e, y in entry["lines_keV_per_decay"] if e >= min_keV]
    if not kept:
        raise ValueError(f"{nuclide} has no photon line of at least {min_keV} keV.")
    kerma = [(e, y * e * air_mu_en_rho(e)) for e, y in kept]
    total = sum(k for _, k in kerma)
    return [(e, k / total) for e, k in kerma]


def line_transmission(material: str, energy_MeV: float, thickness_mm: float) -> float:
    """Point-kernel transmission of one line (ANS-6.4.3 build-up; see buildup.py)."""
    beam = bm.Beam(kind=bm.KIND_MONO, mono_energy_MeV=energy_MeV)
    if bm.data_path(beam, material) != bm.PATH_BUILDUP:
        raise ValueError(f"{material} has no point-kernel data at {energy_MeV * 1000:g} keV.")
    return bm.transmission_of_layer(beam, material, thickness_mm)


def spectrum_transmission(nuclide: str, material: str, thickness_mm: float,
                          min_keV: float = MIN_LINE_KEV) -> float:
    """Air-kerma-weighted point-kernel transmission of the nuclide's spectrum."""
    return sum(w * line_transmission(material, e, thickness_mm)
               for e, w in kerma_weights(nuclide, min_keV))


def thickness_for(nuclide: str, material: str, target: float,
                  min_keV: float = MIN_LINE_KEV, hi_mm: float = 2000.0) -> float:
    """Thickness (mm) at which spectrum_transmission falls to `target` (bisection)."""
    lo, hi = 0.0, hi_mm
    if spectrum_transmission(nuclide, material, hi, min_keV) > target:
        raise ValueError("Target transmission not reached within the search range.")
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if spectrum_transmission(nuclide, material, mid, min_keV) > target:
            lo = mid
        else:
            hi = mid
        if hi - lo < 1e-6:
            break
    return 0.5 * (lo + hi)
