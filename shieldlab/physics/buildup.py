"""
buildup.py
==========
Photon EXPOSURE build-up factors from the ANS-6.4.3 standard reference data, in the
Geometric-Progression (G-P) form of Harima et al. (1986).

Data: `shieldlab/data/buildup_gp.json`, transcribed from the public-domain report
NUREG/CR-5740 (Trubey 1991, ORNL/RSIC-49/R1) by `tools/extract_ans643.py` and
validated in `tests/test_gp_buildup.py` against the report's own tabulated build-up
factors (Table 3) at every energy and depth it lists.

    B(E, x) = 1 + (b - 1)(K^x - 1)/(K - 1)        (K != 1)
            = 1 + (b - 1) x                       (K == 1)
    K(x)    = c x^a + d [tanh(x/Xk - 2) - tanh(-2)] / [1 - tanh(-2)]

with x the depth in mean free paths at the source energy. How the standard's data
are applied here, and why each choice is conservative or follows the standard:

* Depth basis. Mean free paths use the attenuation coefficient WITHOUT coherent
  scattering (standard Section 4.1): the build-up factors were computed without it.
  The material's own mu/rho (materials.json, with coherent scattering) is scaled by
  the ratio of the report's Tables 1a/1b for the matching medium, so the material's
  composition and density stay the app's single source of attenuation data.
* Tissue interface. The infinite-medium exposure build-up factor is multiplied by
  the shield-tissue interface correction C of Table 7 (standard Section 4.2, "for
  radiation protection purposes"). Behind iron or lead a person backscatters more
  than the infinite medium would, by up to 66 % at 60 keV in iron. C is never taken
  below 1 (water's 0.95 is ignored).
* Coherent-scattering correction (Table 8) is optional in the standard and mostly
  below 1 at depth, so it is not applied.
* Energy interpolation. Between tabulated energies the factor is the LARGEST of the
  two neighbouring tabulated energies' values at the same depth and a four-point
  Lagrange estimate in (ln E, ln B). Plain log-log interpolation under-predicted the
  report's own values by up to 25 % in a leave-one-out test (near the build-up
  maximum around 0.1-0.3 MeV); this envelope under-predicted by at most 5.7 % there,
  on intervals twice as wide as the real grid. No interpolation crosses an absorption
  edge.
* Depth. Build-up cannot fall with depth, so each fit is read through its running
  maximum (the iron fits at 15-30 keV dip by under 1 % inside 0-40 mfp).
* Outside the data. Below (above) the tabulated energies the first (last) row is
  used and the result is flagged; build-up falls towards 1 at low energy, so this
  over-estimates. Beyond 40 mfp clamping B would under-estimate, and the G-P
  formula itself cannot be trusted there (for water it turns DOWN after about
  50 mfp). Instead B keeps growing at the rate the fit has at 40 mfp,
  B(x) = B40 + S (K40^(x-40) - 1) / ln K40, with S the slope and K40 the G-P
  multiplication factor at 40 mfp, and the result is flagged for review.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache
from typing import Optional, Sequence

from .. import data_loader as dl

MFP_DATA_LIMIT = 40.0
_TANH_M2 = math.tanh(-2.0)


# ---------------------------------------------------------------------------
# the G-P formula
# ---------------------------------------------------------------------------

def gp_k(x: float, c: float, a: float, xk: float, d: float) -> float:
    """The G-P multiplication factor K(x)."""
    return c * x ** a + d * (math.tanh(x / xk - 2.0) - _TANH_M2) / (1.0 - _TANH_M2)


def gp_log_buildup(x: float, b: float, c: float, a: float, xk: float, d: float) -> float:
    """ln B(x) from the G-P formula, without overflow for deep penetrations."""
    if not math.isfinite(x) or x < 0:
        raise ValueError("Depth in mean free paths must be finite and non-negative.")
    if x == 0:
        return 0.0
    k = gp_k(x, c, a, xk, d)
    if not k > 0:
        raise ValueError("G-P coefficients give a non-positive K at this depth.")
    if abs(k - 1.0) < 1e-9:
        return math.log1p((b - 1.0) * x)
    if k > 1.0:
        # (K^x - 1)/(K - 1) computed in log space: x ln K + ln(1 - K^-x) - ln(K - 1)
        log_ratio = x * math.log(k) + math.log1p(-math.exp(-x * math.log(k))) - math.log(k - 1.0)
        log_term = math.log(b - 1.0) + log_ratio if b > 1.0 else -math.inf
        return log_term if log_term > 40 else math.log1p(math.exp(log_term))
    ratio = (1.0 - k ** x) / (1.0 - k)
    return math.log1p((b - 1.0) * ratio)


def gp_buildup(x: float, b: float, c: float, a: float, xk: float, d: float) -> float:
    """B(x) from the G-P formula (NUREG/CR-5740 Eqs. 2 and 3)."""
    return math.exp(gp_log_buildup(x, b, c, a, xk, d))


# ---------------------------------------------------------------------------
# data access
# ---------------------------------------------------------------------------

def media() -> dict:
    return dl.buildup_gp()["media"]


def medium_for(material: str) -> Optional[str]:
    """The ANS-6.4.3 medium that represents an app material, from materials.json."""
    mat = dl.materials()["materials"].get(material) or {}
    medium = mat.get("buildup_medium")
    if medium is None:
        return None
    if medium not in media():
        raise ValueError(f"materials.json maps {material!r} to unknown build-up medium {medium!r}.")
    return medium


def energy_range(medium: str) -> tuple[float, float]:
    grid = media()[medium]["gp_exposure"]["energy_MeV"]
    return grid[0], grid[-1]


def _row(table: dict, i: int) -> tuple[float, float, float, float, float]:
    return table["b"][i], table["c"][i], table["a"][i], table["Xk"][i], table["d"][i]


def _loglog(x: float, x0: float, x1: float, y0: float, y1: float) -> float:
    f = math.log(x / x0) / math.log(x1 / x0)
    return math.exp(math.log(y0) + f * (math.log(y1) - math.log(y0)))


def _bracket(grid: Sequence[float], energy: float) -> int:
    """Index i with grid[i] <= energy <= grid[i+1] (energy inside the grid)."""
    for i in range(len(grid) - 1):
        if grid[i] <= energy <= grid[i + 1]:
            return i
    raise ValueError("energy outside grid")


def coherent_ratio(medium: str, energy_MeV: float) -> float:
    """mu(without coherent) / mu(with coherent) for the medium (Tables 1a/1b)."""
    tab = media()[medium]["mu_rho_cm2_g"]
    grid = tab["energy_MeV"]
    ratios = [n / w for n, w in zip(tab["without_coherent"], tab["with_coherent"])]
    if energy_MeV <= grid[0]:
        return ratios[0]
    if energy_MeV >= grid[-1]:
        return ratios[-1]
    i = _bracket(grid, energy_MeV)
    return _loglog(energy_MeV, grid[i], grid[i + 1], ratios[i], ratios[i + 1])


def interface_factor(medium: str, energy_MeV: float) -> float:
    """Table 7 shield-tissue correction C (linear in ln E, ends held), never below 1."""
    tab = media()[medium]["interface_correction"]
    grid, values = tab["energy_MeV"], tab["C"]
    if energy_MeV <= grid[0]:
        c = values[0]
    elif energy_MeV >= grid[-1]:
        c = values[-1]
    else:
        i = _bracket(grid, energy_MeV)
        f = math.log(energy_MeV / grid[i]) / math.log(grid[i + 1] / grid[i])
        c = values[i] + f * (values[i + 1] - values[i])
    return max(1.0, c)


def _lagrange(xs: Sequence[float], ys: Sequence[float], x: float) -> float:
    total = 0.0
    for i, (xi, yi) in enumerate(zip(xs, ys)):
        term = yi
        for j, xj in enumerate(xs):
            if j != i:
                term *= (x - xj) / (xi - xj)
        total += term
    return total


_DEPTH_STEP = 0.25


@lru_cache(maxsize=None)
def _running_max(medium: str, i: int) -> tuple:
    """ln of the running maximum of row i's fit on a 0.25-mfp grid over 0-40 mfp."""
    row = _row(media()[medium]["gp_exposure"], i)
    out, best = [], 0.0
    for k in range(int(MFP_DATA_LIMIT / _DEPTH_STEP) + 1):
        best = max(best, gp_log_buildup(k * _DEPTH_STEP, *row))
        out.append(best)
    return tuple(out)


def row_log_buildup(medium: str, i: int, mfp: float) -> float:
    """ln B at depth `mfp` for tabulated energy row i: monotone in depth, continued
    beyond 40 mfp at the fit's own growth rate there (see module docstring)."""
    if not math.isfinite(mfp) or mfp < 0:
        raise ValueError("Depth in mean free paths must be finite and non-negative.")
    row = _row(media()[medium]["gp_exposure"], i)
    peaks = _running_max(medium, i)
    if mfp <= MFP_DATA_LIMIT:
        return max(gp_log_buildup(mfp, *row), peaks[int(mfp / _DEPTH_STEP)])
    log_b40 = peaks[-1]
    slope = (gp_buildup(MFP_DATA_LIMIT, *row)
             - gp_buildup(MFP_DATA_LIMIT - 0.5, *row)) / 0.5
    if slope <= 0:
        return log_b40
    rate = math.log(gp_k(MFP_DATA_LIMIT, *row[1:]))
    u = mfp - MFP_DATA_LIMIT
    if abs(rate) < 1e-9:
        return math.log(math.exp(log_b40) + slope * u)
    if rate < 0 or rate * u < 30:
        return math.log(math.exp(log_b40) + slope * math.expm1(rate * u) / rate)
    # exp(rate*u) dominates: ln(S/r) + r u, plus the B40 - S/r remainder
    log_growth = math.log(slope / rate) + rate * u
    return log_growth + math.log1p((math.exp(log_b40) - slope / rate) * math.exp(-log_growth))


def exposure_log_buildup(medium: str, energy_MeV: float, mfp: float,
                         edges_MeV: Sequence[float] = ()) -> tuple[float, bool]:
    """ln of the infinite-medium exposure build-up factor; see `exposure_buildup`."""
    if not math.isfinite(energy_MeV) or energy_MeV <= 0:
        raise ValueError("Photon energy must be finite and positive.")
    grid = media()[medium]["gp_exposure"]["energy_MeV"]
    if energy_MeV <= grid[0] or energy_MeV >= grid[-1]:
        i = 0 if energy_MeV <= grid[0] else len(grid) - 1
        clamped = not math.isclose(energy_MeV, grid[i], rel_tol=1e-9)
        return row_log_buildup(medium, i, mfp), clamped
    for i, e in enumerate(grid):
        if math.isclose(energy_MeV, e, rel_tol=1e-9):
            return row_log_buildup(medium, i, mfp), False
    i = _bracket(grid, energy_MeV)
    if any(grid[i] < edge < grid[i + 1] for edge in edges_MeV):
        raise ValueError("Build-up interpolation would cross an absorption edge.")
    candidates = [row_log_buildup(medium, i, mfp), row_log_buildup(medium, i + 1, mfp)]
    # Four-point Lagrange in (ln E, ln B) catches a build-up maximum between the two
    # neighbours; the stencil never reaches across an absorption edge.
    lo, hi = max(0, i - 1), min(len(grid) - 1, i + 2)
    while lo < i and any(grid[lo] < edge <= grid[i] for edge in edges_MeV):
        lo += 1
    while hi > i + 1 and any(grid[i + 1] <= edge < grid[hi] for edge in edges_MeV):
        hi -= 1
    if hi - lo >= 2:
        xs = [math.log(grid[k]) for k in range(lo, hi + 1)]
        ys = [row_log_buildup(medium, k, mfp) for k in range(lo, hi + 1)]
        estimate = _lagrange(xs, ys, math.log(energy_MeV))
        if math.isfinite(estimate):
            candidates.append(estimate)
    return max(candidates), False


def exposure_buildup(medium: str, energy_MeV: float, mfp: float,
                     edges_MeV: Sequence[float] = ()) -> tuple[float, bool]:
    """Infinite-medium exposure build-up factor of `medium` at `energy_MeV` and depth `mfp`.

    Returns (B, energy_clamped). Raises ValueError when the energy interval needed
    for interpolation contains an absorption edge.
    """
    log_b, clamped = exposure_log_buildup(medium, energy_MeV, mfp, edges_MeV)
    return _safe_exp(log_b), clamped


def _safe_exp(value: float) -> float:
    return math.exp(value) if value < 700 else math.inf


# ---------------------------------------------------------------------------
# application to a barrier layer
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class BuildupFactor:
    """A build-up factor as applied to one layer, with how it was obtained."""
    log_exposure: float     # ln of the infinite-medium G-P exposure build-up factor
    interface: float        # Table 7 factor applied (>= 1)
    mfp: float              # depth in mean free paths (mu without coherent scattering)
    energy_MeV: float
    medium: str
    energy_clamped: bool    # energy outside the tabulated range; nearest row used
    beyond_data: bool       # deeper than 40 mfp: continued, see module docstring

    @property
    def exposure(self) -> float:
        return _safe_exp(self.log_exposure)

    @property
    def log_value(self) -> float:
        return self.log_exposure + math.log(self.interface)

    @property
    def value(self) -> float:
        """Exposure build-up x interface correction (>= 1)."""
        return _safe_exp(self.log_value)

    @property
    def flags(self) -> list[str]:
        notes = []
        if self.beyond_data:
            notes.append(f"build-up continued beyond the {MFP_DATA_LIMIT:g} mfp data "
                         f"({self.mfp:.1f} mfp in {self.medium})")
        if self.energy_clamped:
            lo, hi = energy_range(self.medium)
            notes.append(f"{self.energy_MeV * 1000:g} keV is outside the ANS-6.4.3 "
                         f"{lo * 1000:g}-{hi * 1000:g} keV range for {self.medium}")
        return notes


def mu_without_coherent(medium: str, energy_MeV: float, mu_rho_cm2_g: float) -> float:
    """Scale a with-coherent mass attenuation coefficient to the without-coherent basis."""
    return mu_rho_cm2_g * coherent_ratio(medium, energy_MeV)


def layer_buildup(medium: str, energy_MeV: float, mu_rho_cm2_g: float,
                  density_kg_m3: float, thickness_mm: float,
                  edges_MeV: Sequence[float] = ()) -> BuildupFactor:
    """Build-up factor for a layer, given the material's own mu/rho WITH coherent."""
    mu_nc = mu_without_coherent(medium, energy_MeV, mu_rho_cm2_g)
    mfp = mu_nc * (density_kg_m3 / 1000.0) * (thickness_mm / 10.0)
    log_exposure, clamped = exposure_log_buildup(medium, energy_MeV, mfp, edges_MeV)
    return BuildupFactor(log_exposure=log_exposure,
                         interface=interface_factor(medium, energy_MeV),
                         mfp=mfp, energy_MeV=energy_MeV, medium=medium,
                         energy_clamped=clamped, beyond_data=mfp > MFP_DATA_LIMIT)


def layer_transmission(medium: str, energy_MeV: float, mu_rho_cm2_g: float,
                       density_kg_m3: float, thickness_mm: float,
                       edges_MeV: Sequence[float] = ()) -> tuple[float, BuildupFactor]:
    """Point-kernel transmission B(x) exp(-x) of one layer, x without coherent scattering."""
    factor = layer_buildup(medium, energy_MeV, mu_rho_cm2_g, density_kg_m3,
                           thickness_mm, edges_MeV)
    if thickness_mm <= 0:
        return 1.0, factor
    # Capped at 1: the infinite-medium kernel can exceed unity for a thin low-Z
    # layer at low energy, which no barrier transmission can do.
    return min(1.0, math.exp(min(0.0, factor.log_value - factor.mfp))), factor
