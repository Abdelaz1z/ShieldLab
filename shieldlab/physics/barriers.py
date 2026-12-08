"""
barriers.py
===========
A BARRIER is an ordered list of material LAYERS (e.g. 150 mm concrete + 2 mm
lead). This module computes the combined transmission of a barrier for a given
beam, the areal weight, and the lead/concrete "equivalent thickness" used to
communicate the result.

A single-material barrier keeps its own broad-beam transmission. A mixed-material
barrier is evaluated with the conservative EQUIVALENT-THICKNESS ENVELOPE of
`multilayer_transmission`: the larger of the product of the per-layer factors and,
for each constituent material in turn, that material's broad-beam curve at the
barrier's total equivalent thickness (each layer converted by matching its own
single-layer transmission, as NCRP 147 converts preshielding into x_pre).
"""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import List

from .. import data_loader as dl
from . import beams as bm
from . import transmission as tx


@dataclass
class Layer:
    """One material layer in a barrier."""
    material: str          # key into materials.json, e.g. 'concrete'
    thickness_mm: float    # layer thickness in millimetres

    def __post_init__(self):
        if not math.isfinite(self.thickness_mm) or self.thickness_mm < 0:
            raise ValueError("Layer thickness must be finite and non-negative.")


@dataclass
class Barrier:
    """An ordered stack of layers (listed from source side to occupied side)."""
    layers: List[Layer] = field(default_factory=list)

    def add(self, material: str, thickness_mm: float) -> "Barrier":
        """Append a layer (returns self so calls can be chained)."""
        self.layers.append(Layer(material, thickness_mm))
        return self

    # --- normalisation -------------------------------------------------------

    def merge_adjacent(self) -> "Barrier":
        """Return an equivalent barrier with neighbouring same-material layers fused.

        Broad-beam transmission is not multiplicative (see
        transmission.combined_transmission), so 3 x 100 mm of concrete and 1 x 300 mm
        of concrete are the same wall but would otherwise get different answers, the
        split one optimistic by roughly an order of magnitude. Fusing them first makes
        the verdict depend on the barrier rather than on how it was typed in.

        Only ADJACENT layers are merged: concrete/lead/concrete is a real sandwich and
        its two concrete courses genuinely see different spectra.
        """
        merged: List[Layer] = []
        for layer in self.layers:
            # A zero-thickness insert cannot separate two physical courses.
            if layer.thickness_mm == 0:
                continue
            if merged and merged[-1].material == layer.material:
                merged[-1] = Layer(layer.material,
                                   merged[-1].thickness_mm + layer.thickness_mm)
            else:
                merged.append(Layer(layer.material, layer.thickness_mm))
        return Barrier(merged)

    def was_merged(self) -> bool:
        """True if this barrier declares adjacent layers of the same material."""
        return len(self.merge_adjacent().layers) != len(self.layers)

    # --- transmission --------------------------------------------------------

    def layer_transmissions(self, beam: bm.Beam) -> List[float]:
        """Transmission factor of each layer for the given beam.

        Reported per DECLARED layer, so the UI breakdown still lines up with the rows
        the user typed. `transmission()` is the one that normalises first.
        """
        return [
            bm.transmission_of_layer(beam, layer.material, layer.thickness_mm)
            for layer in self.layers
        ]

    def transmission(self, beam: bm.Beam) -> float:
        """Combined transmission B of the whole barrier.

        Adjacent same-material layers are fused first so the answer describes the
        physical wall, not the way it was entered; a mixed-material barrier then
        takes the conservative envelope of `multilayer_transmission`.
        """
        return self.transmission_details(beam).total

    def transmission_details(self, beam: bm.Beam) -> MultilayerResult:
        """Total transmission plus the product it was compared with (see below)."""
        return multilayer_transmission(beam, self.merge_adjacent().layers)

    # --- physical descriptors ------------------------------------------------

    def areal_density_kg_m2(self) -> float:
        """Mass per unit area (kg/m^2) = sum of density * thickness over layers.

        A useful proxy for the structural load the barrier puts on the building.
        """
        mats = dl.materials()["materials"]
        total = 0.0
        for layer in self.layers:
            rho = mats.get(layer.material, {}).get("density_kg_m3", 0.0)
            total += rho * (layer.thickness_mm / 1000.0)  # mm -> m
        return total

    def total_thickness_mm(self) -> float:
        return sum(layer.thickness_mm for layer in self.layers)

    def describe(self) -> str:
        """Human-readable one-line description of the barrier."""
        if not self.layers:
            return "(no barrier)"
        return " + ".join(f"{l.thickness_mm:g} mm {l.material}" for l in self.layers)


@dataclass(frozen=True)
class MultilayerResult:
    """How a barrier's transmission was obtained."""
    total: float                      # the transmission used
    product: float                    # product of single-layer broad-beam factors
    reference: str | None = None      # constituent whose equivalent-thickness curve won
    order_margin: float = 1.0         # x-ray factor for a denser layer in front of a lighter one

    @property
    def envelope_factor(self) -> float:
        """total / product: how much the multilayer treatment added (>= 1)."""
        return self.total / self.product if self.product > 0 else 1.0


def multilayer_transmission(beam: bm.Beam, layers: list[Layer]) -> MultilayerResult:
    """Conservative transmission of a stack of (already merged) layers.

    The product of separate single-material broad-beam factors restarts every layer
    on the steep, soft-photon part of its curve. For x rays that part has already been
    filtered out by the layers in front, so the product UNDER-states the dose: by 1.4x
    to ~100x against exact spectral attenuation of synthetic 50-150 kVp spectra
    (tools/validate_multilayer_envelope.py). The envelope keeps the larger of

    * the product, and
    * for each constituent material r: r's broad-beam curve at the barrier's total
      equivalent thickness, every layer converted to the thickness of r with the same
      single-layer transmission. This is how NCRP 147 treats preshielding (x_tot = x +
      x_pre; Simpkin, AAPM Summer School 2007): the later layers are attenuated on the
      flatter, hardened part of the curve instead of from its start.

    For x rays the envelope is order-blind, but transport is not: with a dense layer in
    front of a lighter one the envelope is multiplied by DENSE_FIRST_XRAY_MARGIN (below).

    In that synthetic scan (2,868 cases) the envelope was never more than 0.4% below
    the exact value (lead with steel at 80 kVp) and at most 9x above it. For gamma
    rays, whose curves bend the other way (build-up shoulder), every equivalent-
    thickness term is at most the product, so the product stands; it is conservative
    against Kalos's two-layer build-up formula and published Monte Carlo multilayer
    build-up factors (tests/test_multilayer.py). Pure exponential (TVL) data give the
    product exactly, so megavoltage and TVL-only barriers are unchanged.
    """
    stack = [(layer.material, layer.thickness_mm) for layer in layers]
    result = envelope_transmission(
        stack,
        lambda material, thickness: bm.transmission_of_layer(beam, material, thickness),
        lambda material, target: equivalent_thickness_mm(beam, target, material),
    )
    if beam.kind == bm.KIND_DIAGNOSTIC:
        result = with_order_margin(result, stack)
    return result


# Transport check of the envelope (tools/mc_mixed_barriers.py, data/multilayer_mc.json):
# for x rays through a dense layer followed by a lighter one (lead -> gypsum, lead -> steel)
# the envelope is up to 4.9 % below a slab Monte Carlo. The dense layer filters the beam
# but scatters little; the lighter layer behind it then builds up Compton scatter on a
# hardened beam, which no single-material curve contains. Every layer order is
# order-blind in the envelope, so the margin is applied only to that order. Value: the
# largest factor the study needs to reach MC + 3 s.e. (1.092) with 5 % headroom, rounded up.
DENSE_FIRST_XRAY_MARGIN = 1.15


def dense_first(layers) -> bool:
    """True if some layer is followed (anywhere behind it) by a less dense material."""
    mats = dl.materials()["materials"]
    rho = [mats.get(material, {}).get("density_kg_m3", 0.0) for material, _ in layers]
    return any(rho[i] > rho[j] for i in range(len(rho)) for j in range(i + 1, len(rho)))


def with_order_margin(result: MultilayerResult, layers) -> MultilayerResult:
    """Apply DENSE_FIRST_XRAY_MARGIN to an x-ray envelope when a dense layer leads."""
    if len({material for material, _ in layers}) < 2 or not dense_first(layers):
        return result
    margin = DENSE_FIRST_XRAY_MARGIN
    return MultilayerResult(min(result.total * margin, 1.0), result.product,
                            result.reference, margin)


def envelope_transmission(layers, single, inverse) -> MultilayerResult:
    """The envelope of `multilayer_transmission` for any set of single-material curves.

    layers  : sequence of (material, thickness) pairs, already merged.
    single  : single(material, thickness) -> broad-beam transmission of one layer.
    inverse : inverse(material, transmission) -> thickness of that material giving it.

    Kept separate from the beam data so the method itself can be validated against
    exact spectral attenuation with synthetic curves (tests/test_multilayer.py).
    """
    singles = [single(material, thickness) for material, thickness in layers]
    product = tx.combined_transmission(singles)
    materials = list(dict.fromkeys(material for material, _ in layers))
    if len(materials) < 2 or product <= 0.0:
        return MultilayerResult(product, product)
    best, reference = product, None
    for reference_material in materials:
        try:
            depth = sum(thickness if material == reference_material
                        else inverse(reference_material, value)
                        for (material, thickness), value in zip(layers, singles))
            candidate = single(reference_material, depth)
        except (ValueError, OverflowError):
            continue                     # this constituent cannot serve as the reference
        if math.isfinite(candidate) and candidate > best:
            best, reference = candidate, reference_material
    return MultilayerResult(min(best, 1.0), product, reference)


def equivalent_thickness_mm(beam: bm.Beam, B_target: float, material: str) -> float:
    """Thickness of a SINGLE material that gives transmission B_target for this beam.

    Used to express any barrier as an "equivalent mm of lead" or "equivalent mm
    of concrete", which is how shielding results are usually communicated.
    Uses the analytic inverse where available, else a bracketed numeric search.
    """
    if B_target >= 1.0:
        return 0.0

    # Analytic inverses where we have closed forms ------------------------
    if beam.kind == bm.KIND_DIAGNOSTIC:
        params = bm._diagnostic_archer_params(beam, material)
        if params:
            return tx.archer_thickness_for_B(B_target, *params)
    if beam.kind == bm.KIND_MEGAVOLTAGE:
        tvl = bm._megavoltage_tvl(beam, material)
        if tvl:
            return tx.tvl_thickness_for_B(B_target, tvl[0], tvl[1])
    if beam.kind == bm.KIND_RADIONUCLIDE:
        archer = bm._radionuclide_archer(beam, material)
        if archer:
            return tx.archer_thickness_for_B(B_target, *archer)
        tvl = bm._radionuclide_tvl(beam, material)
        if tvl:
            return tx.tvl_thickness_for_B(B_target, tvl[0], tvl[1])

    # Generic fallback: numeric bisection on thickness --------------------
    return _numeric_thickness_for_B(beam, material, B_target)


def _numeric_thickness_for_B(beam: bm.Beam, material: str, B_target: float,
                             x_hi_mm: float = 5000.0, tol: float = 1e-4) -> float:
    """Bisection search for the thickness giving B_target (monotonic in x)."""
    lo, hi = 0.0, x_hi_mm
    # make sure hi is thick enough to over-attenuate; expand if needed
    for _ in range(8):
        if bm.transmission_of_layer(beam, material, hi) <= B_target:
            break
        hi *= 2
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        B = bm.transmission_of_layer(beam, material, mid)
        if abs(B - B_target) / B_target < tol:
            return mid
        if B > B_target:      # too much getting through -> need more thickness
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)
