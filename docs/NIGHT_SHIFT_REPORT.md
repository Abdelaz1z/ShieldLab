# Night-shift report — 2026-12-06/07

Branch `claude/night-shift-shielding-data-design`, one or more commits per item on top of `main`
(266ef15). Full suite: **460 passed** locally (Python 3.13); CI runs 3.11 and 3.14.
New tests: 176 (`test_gp_buildup` 53, `test_steel_radionuclide` 43,
`test_multilayer` 36, `test_home_page` 44).

Safety invariant held throughout: every physics change raises the estimated dose
or moves it to a published value, and each direction is asserted in a test. No
existing test was weakened or skipped. Two existing tests were changed for a
physics reason (`test_broad_beam_fidelity.py`: water now has a documented
build-up path; the CT check now compares against the explicit narrow-beam formula).

---

## 1. Real photon build-up factors (ANS-6.4.3 G-P)

**Done.** `shieldlab/physics/buildup.py` implements the Harima G-P formula with the
ANS-6.4.3 exposure coefficients for water, concrete, iron (steel) and lead, wired
into the point-kernel path (`beams.data_path` → `PATH_BUILDUP`).

* Source: NUREG/CR-5740 (Trubey 1991, ORNL/RSIC-49/R1), OSTI 5441669 — public domain;
  Tables 5.1 (G-P), 3 (tabulated B), 1a/1b (μ/ρ without/with coherent), 7 (interface).
  Harima et al., Nucl. Sci. Eng. 94, 24 (1986).
* Transcription: `tools/extract_ans643.py` (OCR text, every repair logged, refuses to
  write if a coefficient fails the cross-check); provenance in `buildup_gp.json`,
  `references.json`, `docs/DATA_SOURCES.md`.
* Choices: mfp with μ without coherent scattering (§4.1); Table 7 interface factor
  ≥ 1 (§4.2); energy interpolation = max(neighbours, 4-point Lagrange in ln-ln),
  never across an edge; running max in depth; beyond 40 mfp a growth-rate
  continuation, flagged for review; out-of-range energies clamped and flagged.
* Validation: the coefficients reproduce **every** Table 3 value (all energies ×
  16 depths × 4 media) within the report's stated max deviation + 1.2 %; 14 values
  were also checked by eye on the scanned pages (e.g. iron 1 MeV: 1.85 / 15.8 / 114
  at 1 / 10 / 40 mfp; water 0.5 MeV, 20 mfp: 252).
* Still labelled "point kernel" in the UI and still REVIEW: one representative
  energy is not a proven bound for a polyenergetic spectrum.

## 2. Steel for radionuclides

**Done.** Steel is now `PATH_BROAD` for Tc-99m, Lu-177, I-131 and F-18 (badge-eligible
and offered for room walls).

* Derivation: ENSDF lines ≥ 100 keV (IAEA LiveChart API, `photon_lines.json`),
  air-kerma weights (NIST μen/ρ), each line through the item-1 iron point kernel;
  Archer fit by `tools/derive_steel_tvl.py`, held at or above the derived curve
  wherever T ≤ 0.9 down to 1e-6, parameters rounded conservatively.
* Cross-validation: IAEA SRS 47 Table 22 (NCRP 49) for Co-60/Cs-137/Ir-192 and
  TG-108 Table V (iron, 511 keV). The method is more conservative than NCRP 49 in
  the first decade and at all depths for Ir-192 and TG-108. NCRP 49's deep TVL
  exceeds the method below ~1e-4 (Co-60) and ~8e-4 (Cs-137), so **I-131 steel asks
  for review below T = 1e-3**; for F-18 the fit target is the larger of the derived
  curve and TG-108's.
* No published steel data exist (that I could reach) for Tc-99m or Lu-177: derived only.
* `test_physics_sanity` still passes for the right reasons: I-131 steel needs 74 mm,
  concrete stays cheapest, lead thinnest and lightest.

| Nuclide | TVL₁ (mm) | TVLₑ (mm) | Max fit/derived | Review below T |
|---|---|---|---|---|
| Tc-99m | 24.0 | 15.7 | 1.20 | 1e-6 |
| Lu-177 | 39.9 | 28.4 | 1.72 | 1e-6 |
| I-131 | 60.5 | 44.7 | 1.41 | 1e-3 |
| F-18 | 71.6 | 42.6 | 1.56 | 1e-6 |

## 3. Mixed-material barriers

**Done.** `barriers.multilayer_transmission`: the larger of the old product and, for
each constituent, its broad-beam curve at the barrier's total equivalent thickness
(NCRP 147's preshielding x_pre construction; Simpkin, AAPM Summer School 2007).

* X rays (`tools/validate_multilayer_envelope.py`, exact spectral attenuation of
  synthetic 50–150 kVp spectra, 2,868 two-material cases): product/exact 0.010–0.73
  (the product was always optimistic, up to ~100×); envelope/exact 0.996–9.1.
* Gamma rays: the product of single-layer build-ups is ≥ Kalos's two-layer formula
  with G-P factors (1,638 cases, min 1.017) and ≥ every PENELOPE multilayer value of
  Sandev (2008) Tables 1–2 (by 10–55 %); the envelope reduces to the product.
* Single-material barriers unchanged (tested), every mixed dose ≥ before (tested).
* **Decision: the mixed-barrier REVIEW gate stays on** — inter-layer scatter is not
  validated against measurement or transport. Lifting it is a one-line change in
  `solver.model_review_reasons` once that validation exists. UI text that called
  multilayer results optimistic is rewritten (EN/AR); results show the envelope factor.

## 4. Home v2

**Done.** Merged `claude/blissful-babbage-6xo1g1` (57840b7) and closed every gap against
the HomeV2 artboard — table in `docs/design/README.md`. Highlights:

* **The design's sample window was not true.** It showed REVIEW REQUIRED; the sample
  PET room actually evaluates to **FAIL** in Check mode (2 mm Pb window and door at
  4.5× and 2.1× their weekly goal). The page now shows the engine's real per-path
  statuses, and `tests/test_home_page.py` recomputes every figure on the page.
* "Open sample project" loads the example straight into Room Designer in Check mode.
* IBM Plex Sans / Sans Arabic / Mono self-hosted (OFL) via `theme.fontFaces`;
  tokens in `ui/design_system.py`; contrast ≥ 4.5:1 tested; status = word + shape;
  RTL with bidi-isolated units; no horizontal scroll at 390 px.
* **Pre-existing bug fixed:** loading any project JSON with whole numbers (the
  bundled example included) crashed Room Designer (`st.number_input` mixed types).
* Screenshots (EN/AR, desktop/phone) in `docs/design/screenshots/`.

---

## Self-assessment

* Strongest: item 1 (every tabulated value reproduced, provenance end to end) and the
  honesty fixes in item 4 (a false REVIEW became the real FAIL; a crash found by a test).
* Weakest: item 2 for Tc-99m and Lu-177 rests on the derivation alone; item 3's x-ray
  validation is a narrow-beam spectral model, not transport, so it proves the
  hardening correction but says nothing about inter-layer scatter.
* Review pass (`/code-review` high): no blocking bugs; 2 Arabic-copy nits fixed, 2
  negligible build-up edge cases (< 1 %, iron 15–30 keV) documented and left.
* Not verified: the exact NCRP 147 text (copyrighted, not accessed) — the x_pre
  construction is cited through Simpkin's public AAPM handout.

## Still open

1. Mixed-barrier REVIEW gate (needs a transport/MC comparison for inter-layer scatter).
2. Point kernel for gypsum, glass, brick, wood, barite concrete (equivalent-Z G-P, §4.4).
3. Steel for Cs-137 / Co-60 / Ir-192 / Ga-68 sources (data exist for the first three).
4. Published steel data for Tc-99m and Lu-177 to replace derived-only fits.
5. μ/ρ grids are coarse around 80–150 keV; densify from XCOM.

## Roadmap (priority order)

1. ~~Monte Carlo validation of mixed barriers~~ — done (`slab_mc.py`, 460 cases, see
   DATA_SOURCES). The order-blind envelope was up to 4.9 % low for x rays with a dense
   layer in front of a lighter one (scatter build-up behind a hardening filter); fixed with
   a ×1.15 margin for that order. REVIEW gate lifted for the studied domain (owner decision, 2026-12-09).
2. Equivalent-Z G-P build-up for composite materials → more materials leave narrow-beam.
3. Add Cs-137 / Co-60 / Ir-192 sources with steel (SRS 47 Table 22 already validates the method).
4. Densify μ/ρ grids; re-run `derive_steel_tvl.py` and `validate_multilayer_envelope.py`.
5. Home: replace the representative sample with the real facility case study when available.
