"""
solver.py
=========
Ties the pieces together:

    source term (unshielded dose)  +  barrier (layers)  +  design goal
        -> transmitted dose per component and total
        -> pass/fail verdict and safety margin
        -> required single-material thickness to just meet the goal
        -> preferred (rounded, practical) thickness
        -> lead / concrete equivalent of any barrier

`evaluate()` answers the user's core question: "for THIS combination of
materials and thicknesses, what gets through, is it acceptable, and what is the
scattered (secondary) component?"  `required_thickness()` answers "what
thickness of material X do I need?"
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from . import barriers as ba
from . import beams as bm
from . import sources as src
from ..regulatory import limits as reg


@dataclass
class ComponentResult:
    name: str
    unshielded: float
    transmission: float
    transmitted: float
    detail: str = ""


@dataclass
class Evaluation:
    """Full result of evaluating a barrier against a source and goal."""
    components: List[ComponentResult]
    transmitted_total: float
    transmitted_secondary: float      # scatter + leakage only (the "scattered radiation")
    verdict: reg.Verdict
    unit: str
    barrier_description: str
    areal_density_kg_m2: float
    equivalents: Dict[str, float] = field(default_factory=dict)  # mm Pb / mm concrete
    notes: List[str] = field(default_factory=list)


# Where the mixed-barrier rule was checked against slab Monte Carlo transport
# (tools/mc_mixed_barriers.py, data/multilayer_mc.json: 460 two-layer and 495 three-layer
# cases, every one at or above transport with the x-ray order margin). Outside this domain
# the REVIEW gate stays.
MC_VALIDATED_LAYERS = (2, 3)
MC_VALIDATED_MATERIALS = frozenset({"lead", "gypsum", "concrete", "steel"})
MC_VALIDATED_NUCLIDES = frozenset({"Tc-99m", "Lu-177", "I-131", "F-18"})
MC_VALIDATED_KVP = (60, 150)


def _mc_validated_beam(beam: bm.Beam) -> bool:
    if beam.kind == bm.KIND_DIAGNOSTIC:
        if beam.distribution is not None:
            return beam.distribution != "mammography"
        return beam.kvp is not None and MC_VALIDATED_KVP[0] <= beam.kvp <= MC_VALIDATED_KVP[1]
    return beam.kind == bm.KIND_RADIONUCLIDE and beam.nuclide in MC_VALIDATED_NUCLIDES


def mixed_barrier_mc_validated(source: src.SourceTerm, layers) -> bool:
    """Two or three layers of the studied materials, for studied x-ray / nuclide sources."""
    return (MC_VALIDATED_LAYERS[0] <= len(layers) <= MC_VALIDATED_LAYERS[1]
            and {layer.material for layer in layers} <= MC_VALIDATED_MATERIALS
            and all(_mc_validated_beam(c.beam) for c in source.components))


def model_review_reasons(source: src.SourceTerm, barrier: ba.Barrier) -> list[str]:
    reasons = list(source.review_reasons)
    layers = barrier.merge_adjacent().layers
    if len(layers) > 1 and not mixed_barrier_mc_validated(source, layers):
        reasons.append("Mixed-material barrier: evaluated with the conservative "
                       "equivalent-thickness envelope, which is validated against slab "
                       "Monte Carlo only for two or three layers of lead, gypsum, concrete or steel "
                       "with 60-150 kVp x rays or Tc-99m, Lu-177, I-131, F-18; not for "
                       "this combination.")
    uncertain = sorted({layer.material for layer in layers
                        if any(bm.data_path(c.beam, layer.material) != bm.PATH_BROAD
                               for c in source.components)})
    if uncertain:
        reasons.append("No measured broad-beam model for: " + ", ".join(uncertain))
    buildup_notes = sorted({note for layer in layers for c in source.components
                            for note in bm.buildup_notes(c.beam, layer.material,
                                                         layer.thickness_mm)})
    reasons.extend("ANS-6.4.3 point kernel: " + note for note in buildup_notes)
    reasons.extend(sorted({note for layer in layers for c in source.components
                           for note in bm.radionuclide_review_notes(
                               c.beam, layer.material, layer.thickness_mm)}))
    return reasons


def evaluate(source: src.SourceTerm, barrier: ba.Barrier,
             goal: reg.DesignGoal,
             equivalent_materials=("lead", "concrete")) -> Evaluation:
    """Evaluate a specific barrier against the source and design goal.

    For each unshielded component the barrier transmission is computed with that
    component's own beam (primary vs secondary attenuate differently), then the
    transmitted doses are summed and compared with P/T.
    """
    comp_results: List[ComponentResult] = []
    secondary_names = {"scatter", "leakage", "secondary"}
    transmitted_secondary = 0.0

    envelope_notes = []
    for c in source.components:
        details = barrier.transmission_details(c.beam)
        B = details.total
        transmitted = c.unshielded * B
        comp_results.append(ComponentResult(c.name, c.unshielded, B, transmitted, c.detail))
        if details.reference is not None or details.order_margin != 1.0:
            why = (f"equivalent thickness of {details.reference}; beam hardening"
                   if details.reference is not None else "single-layer product")
            if details.order_margin != 1.0:
                why += (f"; x{details.order_margin:g} for a denser layer in front of a lighter "
                        "one (scatter build-up behind a hardening filter, slab Monte Carlo)")
            envelope_notes.append(
                f"{c.name}: multilayer envelope {details.envelope_factor:.3g}x the single-layer "
                f"product ({why})")
        if c.name in secondary_names or c.name.startswith("scatter ("):
            transmitted_secondary += transmitted

    transmitted_total = sum(cr.transmitted for cr in comp_results)
    review_reasons = model_review_reasons(source, barrier)
    v = reg.verdict(transmitted_total, goal, review_reasons)

    # Express the required attenuation as an equivalent single-material thickness.
    # Equivalent thickness = thickness of that one material giving the SAME total
    # transmitted dose as this barrier (matched on the dominant component).
    equivalents = {}
    if source.components:
        # use the component with the largest transmitted dose for the equivalence beam
        dominant = max(comp_results, key=lambda cr: cr.transmitted)
        dom_beam = next(c.beam for c in source.components if c.name == dominant.name)
        B_overall = (transmitted_total / source.total_unshielded()) if source.total_unshielded() > 0 else 1.0
        for m in equivalent_materials:
            try:
                equivalents[m] = ba.equivalent_thickness_mm(dom_beam, B_overall, m)
            except Exception:
                pass

    ev = Evaluation(
        components=comp_results,
        transmitted_total=transmitted_total,
        transmitted_secondary=transmitted_secondary,
        verdict=v,
        unit=source.unit,
        barrier_description=barrier.describe(),
        areal_density_kg_m2=barrier.areal_density_kg_m2(),
        equivalents=equivalents,
        notes=list(source.notes) + envelope_notes + review_reasons,
    )
    return ev


def required_thickness(source: src.SourceTerm, material: str,
                       goal: reg.DesignGoal,
                       existing: Optional[ba.Barrier] = None,
                       x_hi_mm: float = 5000.0) -> float:
    """Minimum thickness (mm) of one material to bring the TOTAL transmitted dose
    to the goal P/T, optionally on top of an existing barrier.

    Solved by bisection because different components attenuate differently, so
    the total transmitted dose is a sum of decaying terms (monotonic in x).
    Returns 0 if the goal is already met with no added material.
    """
    goal_over_T = goal.P_weekly / goal.occupancy_T if goal.occupancy_T > 0 else goal.P_weekly

    def transmitted_with(x_mm: float) -> float:
        # Built as one barrier rather than multiplying two factors, so that adding
        # more of a material the barrier already ends with merges into that layer
        # instead of being charged as a separate slab (see Barrier.merge_adjacent).
        trial = ba.Barrier(list(existing.layers) if existing else [])
        trial.add(material, x_mm)
        return sum(c.unshielded * trial.transmission(c.beam) for c in source.components)

    if transmitted_with(0.0) <= goal_over_T:
        return 0.0  # already acceptable without this material

    lo, hi = 0.0, x_hi_mm
    # expand hi until it over-attenuates
    for _ in range(10):
        if transmitted_with(hi) <= goal_over_T:
            break
        hi *= 2
    for _ in range(100):
        mid = 0.5 * (lo + hi)
        if transmitted_with(mid) > goal_over_T:
            lo = mid
        else:
            hi = mid
        if hi - lo < 1e-3:
            break
    return hi  # hi side guarantees the goal is met


def preferred_thickness(required_mm: float, material: str) -> float:
    """Round a required thickness UP to a practical/standard increment.

    Standard construction increments by material:
        lead        -> 0.5 mm (sheet lead codes)
        concrete    -> 10 mm
        steel       -> 1 mm
        others      -> 1 mm
    Always rounds up so the goal stays satisfied.
    """
    inc = thickness_increment(material)
    if required_mm <= 0:
        return 0.0
    return math.ceil(required_mm / inc) * inc


def thickness_increment(material: str) -> float:
    """The standard construction increment (mm) a thickness of this material is built in."""
    increments = {"lead": 0.5, "concrete": 10.0, "barite_concrete": 10.0,
                  "steel": 1.0, "gypsum": 1.0, "plate_glass": 1.0,
                  "lead_glass": 1.0, "wood": 5.0, "brick": 10.0}
    return increments.get(material, 1.0)
