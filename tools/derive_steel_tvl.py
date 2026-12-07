"""Derive broad-beam STEEL transmission fits for the app's radionuclides.

    python tools/derive_steel_tvl.py            # print the derivation and validation
    python tools/derive_steel_tvl.py --write    # also update radionuclides.json and
                                                # tests/data/steel_tvl_validation.json
Needs requirements-dev.txt (scipy comes with shap).

1. Derive. shieldlab.physics.spectra carries every photon line of at least 100 keV
   (photon_lines.json, ENSDF via the IAEA LiveChart) through the ANS-6.4.3 point
   kernel for steel (G-P exposure build-up of iron, mu without coherent scattering,
   Table 7 shield-tissue factor; shieldlab/physics/buildup.py) and sums the lines by
   their share of unshielded air kerma (NIST air mu_en/rho).
2. Cross-validate the method where published broad-beam STEEL data exist:
   * IAEA SRS 47 (2006) Table 22, p. 109, citing NCRP 49 Appendix D: HVL1, TVL1 and the
     large-attenuation TVL for Co-60, Cs-137 and Ir-192;
   * AAPM TG-108 (Madsen et al. 2006) Table V, the Archer fit of Monte-Carlo broad-beam
     511 keV transmission through iron, read in two AAPM-hosted 2007 Summer School
     handouts (G. D. Frey, "PET Shielding"; J. A. Anderson, "PET Shielding and Radiation
     Protection") because the report itself is behind the publisher's site.
3. Build a conservative TARGET curve: the larger of the derived curve and every
   published curve for that nuclide (TG-108 for F-18).
   The validation also marks where the method stops being the more conservative of
   the two: for Cs-137 (662 keV) the published large-attenuation TVL (53 mm) exceeds the
   point kernel's below T ~ 8e-4, for Co-60 below ~1e-4. A nuclide whose transmitted
   kerma at that depth is carried by lines >= 600 keV (I-131: 637 and 723 keV) gets
   `review_below_transmission` there: the engine still evaluates the fit, but a steel
   layer transmitting less asks for qualified review. (Imposing Cs-137's TVL on I-131
   instead was tried; one Archer curve cannot follow it and overshot by 10x.)
4. Fit the repo's broad-beam Archer model, B(x) = [(1+b/a) e^(a g x) - b/a]^(-1/g),
   to the target by least squares in ln B, CONSTRAINED to lie at or above the target
   wherever the target is at most 0.9, down to T = 1e-6, with an asymptotic TVL
   (ln 10 / a) no shorter than the target's deepest. Conservative by construction.
   Below T = 1e-6 the engine still evaluates the fit but asks for review.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
from scipy.optimize import least_squares

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from shieldlab.physics import spectra as sp          # noqa: E402
from shieldlab.physics import transmission as tx     # noqa: E402

RADIONUCLIDES = ROOT / "shieldlab" / "data" / "radionuclides.json"
VALIDATION_OUT = ROOT / "tests" / "data" / "steel_tvl_validation.json"

APP_NUCLIDES = ["Tc-99m", "Lu-177", "I-131", "F-18"]
T_MIN = 1e-6            # fit range; thinner transmissions are flagged for review at runtime
STEP_MM = 1.0
# The fit is held at or above the target wherever the target is at most this. Thinner
# layers sit on the point kernel's plateau at T = 1 (the infinite-medium kernel exceeds
# 1 there and is capped), which no attenuating model can follow; the shortfall there is
# reported and tested (< 10 %), and it concerns layers that remove under 10 % of the dose.
# 0.9 balances that shortfall against over-estimation at depth (0.8: up to 10.7 % short;
# 0.95: F-18 up to 2.1x above the derived curve).
CONSERVATIVE_BELOW = 0.9

# IAEA SRS 47 Table 22 (p. 109), steel columns, mm. 'HVL'/'TVL' are the values "based on
# large attenuation"; HVL1/TVL1 the first layers where they differ.
SRS47_TABLE22_STEEL = {
    "Co-60": {"HVL1": 35, "HVL": 21, "TVL1": 87, "TVL": 71},
    "Cs-137": {"HVL1": 30, "HVL": 16, "TVL1": 69, "TVL": 53},
    "Ir-192": {"HVL1": 19, "HVL": 13, "TVL1": 49, "TVL": 43},
}
# AAPM TG-108 Table V, iron, 511 keV broad beam: alpha, beta (cm^-1), gamma.
TG108_IRON = (0.5704, -0.3063, 0.6326)
# Lines at or above this energy carry a spectrum's deep transmission into the region where
# published Cs-137 steel data exceed the point kernel (see review_threshold).
FLOOR_LINE_KEV = 600.0


def tg108_iron(x_mm: float) -> float:
    a, b, g = TG108_IRON
    return tx.archer_transmission(x_mm / 10.0, a, b, g)


def srs47_two_tvl(nuclide: str, x_mm: float) -> float:
    row = SRS47_TABLE22_STEEL[nuclide]
    return tx.tvl_transmission(x_mm, row["TVL1"], row["TVL"])


def derived_curve(nuclide: str, t_min: float = T_MIN):
    xs, ts = [0.0], [1.0]
    x = 0.0
    while ts[-1] > t_min:
        x += STEP_MM
        xs.append(x)
        ts.append(sp.spectrum_transmission(nuclide, "steel", x))
    return np.array(xs), np.array(ts)


def cs137_crossover_transmission() -> float:
    """Derived Cs-137 transmission at which SRS 47's two-TVL steel curve overtakes it."""
    lo, hi = 50.0, 400.0
    for _ in range(100):
        mid = 0.5 * (lo + hi)
        if srs47_two_tvl("Cs-137", mid) > sp.spectrum_transmission("Cs-137", "steel", mid):
            hi = mid
        else:
            lo = mid
    return sp.spectrum_transmission("Cs-137", "steel", hi)


def high_line_share(nuclide: str, x_mm: float) -> float:
    parts = [(e, w * sp.line_transmission("steel", e, x_mm)) for e, w in sp.kerma_weights(nuclide)]
    total = sum(p for _, p in parts)
    return sum(p for e, p in parts if e * 1000 >= FLOOR_LINE_KEV) / total


def review_threshold(nuclide: str) -> float:
    """Transmission below which steel results for this nuclide need review."""
    if any(e * 1000 >= FLOOR_LINE_KEV for e, _ in sp.kerma_weights(nuclide)):
        crossover = cs137_crossover_transmission()
        x = sp.thickness_for(nuclide, "steel", crossover)
        if high_line_share(nuclide, x) >= 0.5:
            return float(f"{crossover:.1e}")
    return T_MIN


def target_curve(nuclide: str):
    xs, derived = derived_curve(nuclide)
    target = derived.copy()
    notes = ["ANS-6.4.3 point kernel over the ENSDF spectrum (lines >= 100 keV)"]
    if nuclide == "F-18":
        published = np.array([tg108_iron(x) for x in xs])
        target = np.maximum(target, published)
        notes.append("TG-108 Table V iron fit (511 keV)")
    return xs, derived, target, notes


def archer_log(x, a, b, g):
    """ln B of the Archer model, vectorised, in log space."""
    ratio = b / a
    arg = a * g * x
    inner_log = np.log1p(ratio * (1.0 - np.exp(-arg))) + arg     # ln[(1+r)e^arg - r]
    return -inner_log / g


def fit_archer(xs, target):
    keep = target >= T_MIN
    x, log_t = xs[keep], np.log(target[keep])
    # the target's last decade (1e-5 to 1e-6): its local TVL bounds the fit's asymptote
    # from below (the local TVL of I-131 and Lu-177 still rises there)
    deep = log_t <= math.log(10.0 * T_MIN)
    slope = np.polyfit(x[deep], log_t[deep], 1)[0]
    tvl_deep = math.log(0.1) / slope

    def unpack(p):
        return math.exp(p[0]), (-1.0 + math.exp(p[1])) * math.exp(p[0]), math.exp(p[2])

    def residual(p):
        a, b, g = unpack(p)
        return archer_log(x, a, b, g) - log_t

    held = log_t <= math.log(CONSERVATIVE_BELOW)

    # 1) unconstrained least squares in ln B from a grid of starts
    best = None
    for a0 in (0.5 * math.log(10) / tvl_deep, math.log(10) / tvl_deep):
        for r0 in (0.2, 0.5, 0.9, 1.5):
            for g0 in (0.3, 0.6, 1.0, 2.0):
                sol = least_squares(residual, [math.log(a0), math.log(r0), math.log(g0)],
                                    bounds=([-12.0, -12.0, -4.0], [2.0, 4.0, 4.0]))
                if best is None or sol.cost < best.cost:
                    best = sol
    # 2) penalise any shortfall below the target, harder each round
    p = best.x
    for weight in (1e1, 1e2, 1e3, 1e4):
        def penalised(q, w=weight):
            r = residual(q)
            return np.concatenate([r, math.sqrt(w) * np.minimum(r[held], 0.0)])
        p = least_squares(penalised, p, bounds=([-12.0, -12.0, -4.0], [2.0, 4.0, 4.0])).x
    # 3) guarantee: with b/a and g held, lowering a raises B at every depth, so the
    #    largest scale s <= 1 that leaves no shortfall is found by bisection; the
    #    asymptotic TVL ln(10)/a must also be no shorter than the target's.
    a, b, g = unpack(p)
    ratio = b / a
    a_cap = math.log(10.0) / tvl_deep

    def short(scale):
        return np.min((archer_log(x, a * scale, ratio * a * scale, g) - log_t)[held]) < 0.0

    lo, hi = 0.0, min(1.0, a_cap / a)
    if short(hi):
        for _ in range(100):
            mid = 0.5 * (lo + hi)
            lo, hi = (lo, mid) if short(mid) else (mid, hi)
        scale = lo
    else:
        scale = hi
    a, b = a * scale, ratio * a * scale
    # Store 6 decimals without losing the guarantee: a lower alpha and a more negative
    # beta both raise B at every depth, so round those down and re-check.
    g = round(g, 6)
    a, b = math.floor(a * 1e6) / 1e6, math.floor(b * 1e6) / 1e6
    while np.min((archer_log(x, a, b, g) - log_t)[held]) < 0.0 or a > a_cap:
        a = round(a - 1e-6, 6)
    final = archer_log(x, a, b, g) - log_t
    if np.min(final[held]) < 0.0:
        raise RuntimeError("The conservative Archer fit fell below its target.")
    return (a, b, g), {"rms_ln": math.sqrt(float(np.mean(final ** 2))),
                       "thin_layer_shortfall": float(1 - math.exp(min(0.0, np.min(final)))),
                       "tvl_deep_target_mm": tvl_deep, "fit_max_mm": float(x[-1]),
                       "unconstrained_rms_ln": math.sqrt(2 * best.cost / len(x)),
                       "alpha_scale": scale}


def layers(fn, levels=(0.5, 0.1, 0.01, 1e-3, 1e-4, 1e-5, 1e-6)):
    """Thickness (mm) at each transmission level for a monotone function fn(x_mm)."""
    out = {}
    for level in levels:
        lo, hi = 0.0, 5000.0
        for _ in range(200):
            mid = 0.5 * (lo + hi)
            if fn(mid) > level:
                lo = mid
            else:
                hi = mid
        out[level] = 0.5 * (lo + hi)
    return out


def summary(depths):
    return {
        "HVL1_mm": round(depths[0.5], 1),
        "TVL1_mm": round(depths[0.1], 1),
        "TVL2_mm": round(depths[0.01] - depths[0.1], 1),
        "TVL3_mm": round(depths[1e-3] - depths[0.01], 1),
        "TVL_1e-4_to_1e-6_mm": round((depths[1e-6] - depths[1e-4]) / 2, 1),
        "thickness_mm": {f"{k:g}": round(v, 1) for k, v in depths.items()},
    }


def _put_steel(text: str, nuclide: str, entry: dict) -> str:
    """Insert or replace the one-line steel entry of a nuclide, keeping the file's layout."""
    start = text.index(f'"{nuclide}": {{')
    shielding = text.index('"shielding": {', start)
    end = text.index("\n      },", shielding)              # end of the shielding block
    block = text[shielding:end]
    line = f'"steel":           {json.dumps(entry, ensure_ascii=False)}'
    if '"steel":' in block:
        old = block[block.index('"steel":'):]
        old = old.split("\n", 1)[0]
        new_block = block.replace(old, line)
    else:
        last = block.rstrip().splitlines()[-1]
        new_block = block.replace(last, last + ",\n        " + line)
    return text[:shielding] + new_block + text[end:]


def _put_note(text: str, note: str) -> str:
    entry = f'  "_steel_note": {json.dumps(note, ensure_ascii=False)},\n\n'
    if '"_steel_note":' in text:
        start = text.index('  "_steel_note":')
        end = text.index("\n\n", start) + 2
        return text[:start] + entry + text[end:]
    anchor = text.index('  "radionuclides": {')
    return text[:anchor] + entry + text[anchor:]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)

    validation = {"method_vs_published": {}, "fits": {}}

    print("Method check against published broad-beam steel data")
    for nuclide, row in SRS47_TABLE22_STEEL.items():
        derived = layers(lambda x, n=nuclide: sp.spectrum_transmission(n, "steel", x))
        ratio = {f"{x}": round(srs47_two_tvl(nuclide, x)
                               / sp.spectrum_transmission(nuclide, "steel", x), 3)
                 for x in (50, 100, 150, 200, 250, 300)}
        validation["method_vs_published"][nuclide] = {
            "published": {"source": "IAEA SRS 47 Table 22 (NCRP 49 Appendix D)", **row},
            "derived": summary(derived),
            "published_over_derived_transmission": ratio,
        }
        print(f"  {nuclide:7s} derived HVL1 {derived[0.5]:5.1f} TVL1 {derived[0.1]:5.1f} "
              f"| SRS47 HVL1 {row['HVL1']} TVL1 {row['TVL1']} TVL {row['TVL']} "
              f"| T_pub/T_der {ratio}")
    tg = layers(tg108_iron)
    der = layers(lambda x: sp.spectrum_transmission("F-18", "steel", x))
    validation["method_vs_published"]["F-18"] = {
        "published": {"source": "AAPM TG-108 Table V (Archer fit, iron, 511 keV)",
                      "alpha_per_cm": TG108_IRON[0], "beta_per_cm": TG108_IRON[1],
                      "gamma": TG108_IRON[2], **summary(tg)},
        "derived": summary(der),
        "published_over_derived_transmission": {
            f"{x}": round(tg108_iron(x) / sp.spectrum_transmission("F-18", "steel", x), 3)
            for x in (50, 100, 150, 200, 250)},
    }
    print(f"  F-18    derived TVL1 {der[0.1]:5.1f} | TG-108 TVL1 {tg[0.1]:5.1f}; "
          f"1e-6 at {der[1e-6]:.0f} mm vs {tg[1e-6]:.0f} mm")

    text = RADIONUCLIDES.read_text(encoding="utf-8")
    print("\nConservative Archer fits (alpha, beta per mm; gamma)")
    for nuclide in APP_NUCLIDES:
        xs, derived, target, notes = target_curve(nuclide)
        (a, b, g), info = fit_archer(xs, target)
        fitted = layers(lambda x: tx.archer_transmission(x, a, b, g))
        worst_over = float(np.max(archer_log(xs[target >= T_MIN], a, b, g)
                                  - np.log(derived[target >= T_MIN])))
        entry = {
            "archer": {"alpha_per_mm": a, "beta_per_mm": b, "gamma": g},
            "HVL1_mm": round(fitted[0.5], 1),
            "TVL1_mm": round(fitted[0.1], 1),
            "TVLe_mm": round(math.log(10.0) / a, 1),
            "fit_range": {"min_transmission": T_MIN, "max_thickness_mm": info["fit_max_mm"]},
            "review_below_transmission": review_threshold(nuclide),
            "derived": "_steel_note",
            "basis": notes,
            "ref": ["NUREG_CR5740", "IAEA_LIVECHART", "HUBBELL"]
                   + (["TG108", "AAPM_SS2007"] if nuclide == "F-18" else [])
                   + (["SRS47"] if review_threshold(nuclide) > T_MIN else []),
        }
        text = _put_steel(text, nuclide, entry)
        validation["fits"][nuclide] = {
            "archer": entry["archer"], "basis": notes, "rms_ln_target": round(info["rms_ln"], 4),
            "thin_layer_shortfall": round(info["thin_layer_shortfall"], 4),
            "review_below_transmission": review_threshold(nuclide),
            "max_ln_over_derived": round(worst_over, 3),
            "fit": summary(fitted),
            "derived": summary(layers(lambda x, n=nuclide: sp.spectrum_transmission(n, "steel", x))),
        }
        print(f"  {nuclide:7s} a={a:.5f} b={b:.5f} g={g:.4f}  TVL1 {fitted[0.1]:.1f} mm, "
              f"TVLe {math.log(10) / a:.1f} mm, rms(ln) {info['rms_ln']:.3f} "
              f"(unconstrained {info['unconstrained_rms_ln']:.3f}), alpha scale "
              f"{info['alpha_scale']:.3f}, max over derived x{math.exp(worst_over):.2f}, "
              f"thin-layer shortfall {100 * info['thin_layer_shortfall']:.1f}%")

    if args.write:
        note = (
            "Steel entries are DERIVED, not tabulated: every ENSDF photon line >= 100 keV "
            "(photon_lines.json) is carried through the ANS-6.4.3 point kernel for iron "
            "(NUREG/CR-5740 G-P exposure build-up, mu without coherent scattering, Table 7 "
            "shield-tissue factor) and the lines are summed by unshielded air kerma; the "
            "Archer model is then fitted at or above that curve, and above every published "
            "curve, down to T = 1e-6 (tools/derive_steel_tvl.py). Below "
            "review_below_transmission a steel layer needs qualified review. Cross-validated against "
            "IAEA SRS 47 Table 22 (NCRP 49) and AAPM TG-108 Table V; see "
            "tests/data/steel_tvl_validation.json and docs/DATA_SOURCES.md.")
        text = _put_note(text, note)
        json.loads(text)                                   # still valid JSON
        RADIONUCLIDES.write_text(text, encoding="utf-8")
        VALIDATION_OUT.write_text(json.dumps(validation, indent=1) + "\n", encoding="utf-8")
        print(f"\nwrote {RADIONUCLIDES.relative_to(ROOT)} and {VALIDATION_OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
