# Data sources and provenance

Every number ShieldLab computes with lives in `shieldlab/data/*.json`. Each file
names its sources; `shieldlab/data/references.json` holds the full citations. This
page records **where the newer datasets came from, how they were transcribed or
derived, and how they are validated**. Copyrighted documents are never committed;
public-domain ones are cited by URL and not redistributed either, to keep the
repository small.

## ANS-6.4.3 photon build-up factors — `buildup_gp.json`

| | |
|---|---|
| Source | D. K. Trubey, *New Gamma-Ray Buildup Factor Data for Point Kernel Calculations: ANS-6.4.3 Standard Reference Data*, NUREG/CR-5740 (ORNL/RSIC-49/R1), ORNL for the US NRC, August 1991 |
| Where | OSTI ID 5441669 — <https://www.osti.gov/biblio/5441669>, full text <https://www.osti.gov/servlets/purl/5441669> |
| Status | US Government contractor report, public domain. It reprints the ANS-6.4.3 reference data; the ANSI/ANS standard itself is copyrighted and was not used. |
| Tables used | 5.1 G-P exposure coefficients (water p. II-94, concrete II-96, iron II-85, lead II-92); 3 tabulated exposure build-up factors (validation only; water II-42, concrete II-44, iron II-33, lead II-40); 1a/1b μ/ρ without/with coherent scattering (II-10/11, II-13/14); 7 shield-tissue interface factors (II-111…II-114) |
| Transcription | `tools/extract_ans643.py` reads the report's OCR text layer (`pdftotext -layout`), repairs OCR glyphs explicitly and logs every repair, and refuses to write if any shipped coefficient fails the cross-check below |
| Validation | `tests/test_gp_buildup.py`: the G-P coefficients reproduce **every** tabulated exposure build-up factor of Table 3 (25–31 energies × 16 depths per medium, 0.5–40 mfp) within the maximum deviation the report states for that fit plus 1.2 % for 3-figure rounding; 14 values and the iron coefficients were also checked by eye against the scanned pages |

**Formula** (Harima et al., Nucl. Sci. Eng. 94, 24 (1986); NUREG/CR-5740 Eqs. 2–3):
`B = 1 + (b−1)(K^x−1)/(K−1)`, `K(x) = c·x^a + d·[tanh(x/X_k − 2) − tanh(−2)]/[1 − tanh(−2)]`,
x in mean free paths.

**How it is applied** (`shieldlab/physics/buildup.py`):

| Choice | Why |
|---|---|
| Exposure (air-kerma) build-up, point isotropic source, infinite medium | The design quantities are air kerma (NCRP) or dose derived from it |
| Depth in mfp uses μ **without** coherent scattering: the material's own μ/ρ × (Table 1a / Table 1b) for its ANS medium | Standard §4.1: the build-up factors were computed without coherent scattering. Ignoring this would make the attenuation exponent 7 % too large in lead at 0.4 MeV |
| Multiply by the Table 7 shield-tissue interface factor C, never below 1 | Standard §4.2 ("for radiation protection purposes"). Behind iron, tissue backscatter raises the dose by up to 66 % (60 keV) |
| Table 8 coherent-scattering corrections not applied | Optional in the standard; mostly ≤ 1 at depth, so applying them would lower the dose |
| Between tabulated energies: the largest of the two neighbours and a 4-point Lagrange estimate in (ln E, ln B), never across an absorption edge | Leave-one-out on Table 3: plain log-log interpolation under-predicted by up to 25 % near the build-up maximum; this envelope by ≤ 6 % on intervals twice as wide as the real grid |
| Running maximum in depth (0–40 mfp) | Build-up cannot fall with depth; some iron fits at 15–30 keV dip by < 1 % |
| Beyond 40 mfp: B continues at the fit's growth rate at 40 mfp, `B40 + S·(K40^(x−40) − 1)/ln K40`; flagged for review | Clamping B would under-estimate; the raw G-P formula turns *down* after ~50 mfp for water |
| Energy outside 15 keV–15 MeV (lead 30 keV–15 MeV): nearest row, flagged | Build-up falls towards 1 at low energy, so this over-estimates |
| Transmission capped at 1 | The infinite-medium kernel exceeds 1 in the first mfp of water at 60–150 keV, which no barrier can do |

**Which materials use it.** `materials.json` maps `buildup_medium`: lead → lead,
steel → iron (carbon steel is ~98 % Fe), concrete → ANS "NBS concrete", water → water.
It applies only where no measured broad-beam dataset exists for that beam
(`beams.data_path` = `PATH_BUILDUP`). Because it represents a beam by one energy
(kVp/2, or the principal gamma line), such results still require model review.
Gypsum, glass, brick, wood and barite concrete have no ANS-6.4.3 medium and stay
narrow-beam (`PATH_NARROW`); equivalent-Z interpolation (standard §4.4) is on the
roadmap.

## Steel for radionuclides — `radionuclides.json` → `shielding.steel`

Steel had no broad-beam dataset for any radionuclide, so it was evaluated
narrow-beam (optimistic) and kept out of room walls and the optimiser's badges.
It now has a **derived, cross-validated Archer fit** for each of the app's
radionuclides (`tools/derive_steel_tvl.py`).

**Derivation.** `shieldlab/physics/spectra.py` carries every photon line of at least
100 keV through the ANS-6.4.3 point kernel for iron (above) and sums the lines by their
unshielded air kerma: `T(x) = Σ wᵢ Tᵢ(x)`, `wᵢ ∝ yᵢ Eᵢ (μen/ρ)air(Eᵢ)`.

| Input | Source |
|---|---|
| Photon lines (keV, photons/decay ≥ 0.1 %) | ENSDF evaluations via the IAEA LiveChart API (`photon_lines.json`, `tools/fetch_photon_lines.py`; evaluation authors and cut-off dates recorded per nuclide). Cross-checked against the NNDC table already in `room/surrogate_e.py` |
| (μen/ρ) of air | NIST, Hubbell & Seltzer, <https://physics.nist.gov/PhysRefData/XrayMassCoef/ComTab/air.html> |
| Steel point kernel | NUREG/CR-5740 (ANS-6.4.3), iron; steel density 7800 kg/m³ (SRS 47) |

Photons below 100 keV (K x-rays, I-131's 80 keV and Lu-177's 72 keV gammas) are left out
and the weights renormalised: through steel each transmits less than the kept lines at
every depth, so this raises T (tested).

**Published broad-beam steel data used for validation**

| Source | What | How it was read |
|---|---|---|
| IAEA SRS 47 (2006), Table 22, p. 109, citing NCRP 49 App. D | HVL₁, TVL₁ and large-attenuation TVL of steel for Co-60, Cs-137, Ir-192 | `www-pub.iaea.org/MTCD/Publications/PDF/Pub1223_web.pdf`, page image checked |
| AAPM TG-108 (Madsen et al. 2006), Table V | Archer fit of Monte-Carlo broad-beam 511 keV transmission in iron: α = 0.5704 cm⁻¹, β = −0.3063 cm⁻¹, γ = 0.6326 | The report is behind the publisher; Table V was read in two AAPM-hosted 2007 Summer School handouts (G. D. Frey; J. A. Anderson) |

**Method vs published** (thickness in mm; ratio = published / derived transmission)

| Nuclide | Published HVL₁ / TVL₁ / TVL | Derived HVL₁ / TVL₁ / TVL₂ / TVL₃ / deep TVL | T_pub / T_der at 50 / 100 / 150 / 200 / 250 / 300 mm |
|---|---|---|---|
| Co-60 | 35 / 87 / 71 | 39.6 / 97.1 / 70.6 / 66.1 / 62.2 | 0.69 / 0.72 / 0.71 / 0.78 / 0.90 / **1.08** |
| Cs-137 | 30 / 69 / 53 | 32.1 / 74.4 / 52.0 / 48.6 / 45.4 | 0.71 / 0.79 / 0.90 / **1.14** / **1.57** / **2.29** |
| Ir-192 | 19 / 49 / 43 | 25.9 / 58.8 / 42.9 / 42.2 / 42.5 | 0.60 / 0.59 / 0.63 / 0.66 / 0.68 / 0.69 |
| F-18 (TG-108) | 21.7 / 58.0 / 43.3, 41.0, deep 40.4 | 29.2 / 66.4 / 45.9 / 43.0 / 40.2 | 0.70 / 0.57 / 0.48 / 0.45 / 0.45 / – |

The method is **more conservative** than every published curve in the first decades,
and at every depth for Ir-192 and for 511 keV (TG-108, modern Monte Carlo, agrees on the
deep TVL: 40.4 vs 40.2 mm). NCRP 49's single "large-attenuation" TVL for Cs-137 (53 mm)
and Co-60 (71 mm) exceeds the point kernel's below T ≈ 1e-3 and 1e-4: the kernel gives
45–47 mm at 662 keV, consistent with iron's tabulated build-up growth, so NCRP 49's
value looks like a rounded engineering envelope — but it is the more conservative one.
Applied to the app:

* **F-18**: the fit target is the larger of the derived curve and TG-108's.
* **I-131**: below T = 1e-3 its transmitted kerma is carried by its 637 and 723 keV
  lines, where the Cs-137 comparison stops being conservative. Its steel entry has
  `review_below_transmission = 1e-3`: a thicker steel layer is still evaluated but the
  result asks for qualified review (`solver.model_review_reasons`). Imposing Cs-137's
  53 mm TVL on I-131 instead was tried and rejected: one Archer curve could not follow
  it and over-estimated by 10×.
* Tc-99m, Lu-177: no published steel data were accessible; derived only.

**Fit.** The Archer model `B(x) = [(1+β/α) e^{αγx} − β/α]^{−1/γ}` is fitted by least
squares in ln B and then held **at or above** the target wherever the target is ≤ 0.9,
down to T = 1e-6, with an asymptotic TVL (ln 10/α) no shorter than the target's last
decade. Parameters are rounded in the conservative direction. Below T = 1e-6 a steel
layer asks for review.

| Nuclide | α (mm⁻¹) | β (mm⁻¹) | γ | HVL₁ | TVL₁ | TVLₑ | Max fit / derived | Thin-layer shortfall* | Review below T |
|---|---|---|---|---|---|---|---|---|---|
| Tc-99m | 0.146425 | −0.134761 | 2.090933 | 12.2 | 24.0 | 15.7 | 1.20 | 8.0 % | 1e-6 |
| Lu-177 | 0.080999 | −0.071387 | 2.292898 | 19.0 | 39.9 | 28.4 | 1.72 | 4.0 % | 1e-6 |
| I-131 | 0.051502 | −0.046673 | 2.906303 | 28.4 | 60.5 | 44.7 | 1.41 | 4.6 % | 1e-3 |
| F-18 | 0.054040 | −0.046524 | 1.226687 | 35.7 | 71.6 | 42.6 | 1.56 | 4.8 % | 1e-6 |

\* Layers transmitting more than 90 %: the point kernel exceeds 1 there and is capped,
which no attenuating curve can follow. Every fit transmits more than the old
narrow-beam estimate at every thickness tested.

Validation tests: `tests/test_steel_radionuclide.py` (re-derives the curve with the
runtime code; the numbers above are in `tests/data/steel_tvl_validation.json`).

## Mixed-material barriers — `barriers.multilayer_transmission`

No new data file: the method recombines the single-material curves already in the
repository. Sources for the method and for its validation:

| Source | What was used |
|---|---|
| D. J. Simpkin, *Radiation Shielding of Diagnostic X-ray Facilities*, AAPM Summer School 2007 (www.aapm.org/meetings/07ss/documents/simpkinradiationshielding.pdf) | Preshielding as a pseudo-barrier whose equivalent thickness x_pre gives the same transmission (x_tot = x + x_pre), as in NCRP 147 §4; the large-x slope of a broad-beam curve as the "hard" HVL. |
| T. Sandev, *Monte Carlo simulation of buildup factors for single and multi-layer shields by using PENELOPE code*, Proc. 2nd Conf. Medical Physics & Biomedical Engineering, Skopje 2008 (INIS record 61fvm-gfc14) | Table 1 (point isotropic, 3 MeV, exposure) and Table 2 (pencil beam, 1 MeV, absorbed dose) multilayer build-up factors for lead/iron/water; eq. 7 (Kalos, Z1 > Z2). |
| M. Lištjak et al., *Buildup factors for multilayer shieldings in deterministic methods and their comparison with Monte Carlo* (OSTI/ETDE 21176429) | Context: Broder's rule deviates by > 55 %, Harima–Nishiwaki by < 9 %; infinite-medium single-material build-up is conservative. |
| xraydb (Elam, Ravel & Sieber) elemental μ/ρ; NIST air μen/ρ (NISTIR 5632, Table 4) | Synthetic x-ray spectra for the method check below. |

**Method.** For a barrier with more than one material, the transmission is the larger
of (a) the product of the single-layer broad-beam factors and (b) for each constituent
r, r's broad-beam curve at the barrier's total thickness expressed in r (each other
layer converted to the thickness of r giving the same single-layer transmission). Term
(b) is NCRP 147's preshielding construction applied to every layer. The result is
never below the product, so every mixed-barrier dose is the same or higher than before.

**Validation.**

* X rays — `tools/validate_multilayer_envelope.py` computes exact narrow-beam
  attenuation of Kramers spectra (50–150 kVp, 2.5 mm Al, air-kerma weighted) through
  two materials out of lead, concrete, gypsum, steel and plate glass (2,868 cases):

  | Quantity | Min | Max |
  |---|---|---|
  | product / exact | 0.0104 | 0.734 |
  | envelope / exact | 0.996 | 9.09 |

  The product was below the exact value in every case (it ignores beam hardening).
  The envelope was at most 0.4 % below it (2 mm lead + 1 mm steel at 80 kVp). This is
  a check of the spectral-hardening method only; it contains no inter-layer scatter.
* Gamma rays — the product of single-layer build-up factors is never below Kalos's
  formula evaluated with the ANS-6.4.3 G-P factors (lead in front of water, concrete
  or iron, 0.5–15 MeV, 0.5–10 + 0.5–20 mfp: 1,638 cases, minimum ratio 1.017), and it
  is above every PENELOPE multilayer value in Sandev's Tables 1–2 (by 10–55 %). Our
  own G-P lead × water product at 3 MeV, 1 + 1 mfp is 2.34 against 2.00 (MC).
  For gamma curves the envelope therefore equals the product.

**Transport check.** The combination rule was checked against the slab Monte Carlo
below (460 two-layer and 495 three-layer cases). It is order-blind and was up to 4.9 % below transport for x
rays through a dense layer followed by a lighter one; those barriers now carry a ×1.15
margin (`DENSE_FIRST_XRAY_MARGIN`), and every case is then at or above transport. Inside
that study's domain — two or three layers of lead, gypsum, concrete or steel, with 60–150 kVp x
rays (NCRP 147 workload distributions except mammography) or Tc-99m, Lu-177, I-131,
F-18 — a mixed barrier no longer asks for model review (owner decisions, 2026-12-09 for two
layers, 2026-12-10 for three).
Any other mixed barrier (more layers, other materials, mammography, megavoltage,
other nuclides) still does (`solver.model_review_reasons`). Neither is validated
against measurement. The result is reported with the envelope factor
(`Evaluation.notes`). Tests: `tests/test_multilayer.py`, `tests/test_slab_mc.py`.

## Monte Carlo check of mixed barriers — `multilayer_mc.json`

Engine `shieldlab/physics/slab_mc.py`, generator `tools/mc_mixed_barriers.py`. The app never runs it;
the results file and `tests/test_slab_mc.py` record what it found.

| Source | What was used |
|---|---|
| `shieldlab/data/transport_tables.npz` (room tier; xraylib, Geant4 compositions) | Partial cross sections, S(x), F(x)², NIST air μen/ρ — the tables the room tier was validated with against GATE. Every partial is present only to 794.5 keV; the engine refuses higher energies. |
| xraydb (Elam, Ravel & Sieber) | Pb K edge 88.0 keV, ω_K 0.978, jump ratio 4.73, K-line energies/intensities (K fluorescence). Al μ/ρ for the 2.5 mm filter. |
| ANS-6.4.3 G-P exposure build-up (`buildup_gp.json`, NUREG/CR-5740) | The reference the engine is benchmarked against. |
| `shieldlab.room.transport_engine.LINES` | F-18, Tc-99m, I-131, Lu-177 photon lines. |

**Benchmark (`validation`, 75 points).** Point isotropic source in an infinite medium,
64,000 histories per point, against ANS-6.4.3 G-P exposure build-up, 1–10 mfp:
concrete 100–600 keV 1.00–1.12 × G-P (composition: Geant4 concrete vs ANS concrete),
steel 0.91–1.05 (stainless vs iron), lead 200–600 keV 0.91–1.02. Lead at 100 keV is
1.13 → 0.83 × G-P from 1 to 10 mfp: below the Pb K edge the build-up is carried by
K fluorescence and is exponentially sensitive to μ(Kα)/μ(100 keV), so it is the least
certain point. Test bounds: 15 % everywhere (20 % for lead 100 keV).

**Study (`study`, 460 cases).** Broad-beam slab transmission of two-layer barriers, both
orders, for 60/80/100/125/150 kVp (Kramers, 2.5 mm Al) and Tc-99m, Lu-177, I-131, F-18;
lead 0.5–12 mm, gypsum 16–32 mm, concrete 50–200 mm, steel 1–20 mm; 128,000 histories,
largest relative s.e. 4.6 %. The envelope and the product are computed from the MC's own
single-material curves (30 points each), so only the combination rule is tested.
`envelope_raw` is the order-blind envelope, `envelope` the app's rule with the x-ray
order margin below.

| Pair (front → back) | Cases | Order-blind envelope / MC | App rule / MC |
|---|---|---|---|
| lead → gypsum | 50 | 0.951–1.19 (x rays ×1.15) | 1.007–1.19 |
| gypsum → lead | 50 | 1.06–1.36 | 1.06–1.36 |
| lead → concrete | 59 | 1.04–4.7 | 1.04–4.7 |
| concrete → lead | 59 | 1.48–19 | 1.48–19 |
| steel → concrete | 58 | 1.07–1.6 | 1.16–1.6 |
| concrete → steel | 58 | 1.25–3.8 | 1.25–3.8 |
| lead → steel | 63 | 0.955–3.0 (x rays ×1.15) | 1.021–3.0 |
| steel → lead | 63 | 1.004–2.5 | 1.004–2.5 |

* **Cause of the x-ray shortfall.** The envelope is order-blind; transport is not. A dense
  layer in front hardens the beam but scatters little; the lighter layer behind it then
  builds up Compton scatter on the hardened beam, which no single-material curve holds.
  60 kVp, 1 mm lead + 16 mm gypsum: same uncollided transmission in both orders, but
  build-up 1.90 with lead in front against 1.64 behind. Order-blind envelope: 32 of 298
  x-ray cases below 1, 23 by more than 3 s.e., all with the denser layer in front; worst
  0.951 (60 kVp, 0.5 mm lead + 16 mm gypsum).
* **Fix.** For diagnostic beams the envelope is multiplied by
  `barriers.DENSE_FIRST_XRAY_MARGIN` = 1.15 when a layer is followed by a less dense one:
  the largest factor any study case needs to reach MC + 3 s.e. (1.092) plus 5 %, rounded
  up. With it every x-ray case is at or above transport (minimum 1.004, steel → lead,
  which gets no margin and is conservative on its own).
* Gamma rays: the order-blind envelope is at or above transport in every case
  (minimum 1.007), so no margin is applied.
* The product of single-layer broad-beam curves understates transport badly: down to
  0.03 for x rays and 0.52 for gammas (Lu-177, 12 mm lead + 200 mm concrete).
* With 12-point curves the shortfall looked ~1 % smaller (0.959): linear log-interpolation
  overstates the equivalent thickness. The tool now uses 30 points.

**Three layers (`study3`, 495 cases).** Same engine, sources and statistics. All 24 orders of
three different materials plus six A-B-A sandwiches (gypsum/lead/gypsum, concrete/lead/concrete,
gypsum/steel/gypsum, concrete/steel/concrete, lead/gypsum/lead, steel/concrete/steel), each at a
thin set (x rays: lead 0.5, gypsum 16, concrete 50, steel 1 mm; gammas: 2, 16, 100, 6 mm) and a
thick set (x rays: 1.5, 32, 100, 3 mm; gammas: 6, 32, 150, 20 mm); cases whose single-layer
product is below 10⁻⁸ are skipped. Largest relative s.e. 3.7 %.

| | Cases | Order-blind envelope / MC | App rule / MC | Product / MC |
|---|---|---|---|---|
| x rays | 263 | 0.978–15 | **1.125–15** | down to 0.007 |
| gammas | 232 | 1.064–25 | **1.064–25** | down to 0.12 |

* The lowest x-ray case is again a dense layer in front (80 kVp, lead 0.5 → steel 1 →
  gypsum 16 mm): 0.978 without the margin, 1.125 with it. Every three-layer case with an order
  margin has a dense layer ahead of a lighter one, so the two-layer margin covers three layers
  with room to spare.
* With this, two- and three-layer barriers inside the domain above carry no REVIEW gate.
  Four or more layers still do.

**Limits.** Infinite slabs, normal incidence, no electrons or bremsstrahlung, coherent
scatter on, Pb K fluorescence only; Kramers spectra, not measured ones; nothing above
794.5 keV.

## Room tier against GATE — `room_one_two_layer_gate.json`, `room_three_layer_gate.json`

The room Monte Carlo tier (`shieldlab/room/transport_mc.py`) transports every wall layer. It
also models lead's K fluorescence. Walls of one, two and three layers were checked against
**GATE 10.1.2 (Geant4 11.4,
`G4EmStandardPhysics_option4`, analog, fluorescence on, photon production cut 0.1 mm)** with
`tools/gate_room_layers/` (its README gives the set-up).

* **Room:** 5 × 4 × 2.8 m, 200 mm concrete slabs, point source at (2.0, 1.5, 1.0) m, no
  openings. Two wall sets (`layers.py --set`):
  * one or two layers: lead 1–3 mm, concrete 150–200 mm, concrete/lead, lead/concrete,
    lead/gypsum, steel/concrete;
  * three layers: concrete/lead/gypsum, gypsum/lead/gypsum, concrete/steel/gypsum,
    gypsum/steel/concrete or steel/concrete/lead (0.5–10 mm metal).
* **Same inputs in both codes:** the same boxes, the same Geant4 compositions at Geant4
  densities, the same photon lines and the same 0.25 m air spheres 0.3 m beyond each outer
  face. GATE scores the photon track length × E × μen/ρ(air), with ShieldLab's NIST table. Each
  nuclide uses 2 × 10⁸ primaries.
* **Result:** ShieldLab / GATE, 16 points (4 nuclides × 4 walls) per set:

  | Walls | Range | Median |
  |---|---|---|
  | one or two layers | **0.937–1.017** | 0.999 |
  | three layers | **0.948–1.033** | 0.992 |

  The lowest one/two-layer point is Tc-99m behind 150 mm concrete (±3 % ShieldLab s.e.).
* **Pb K fluorescence** (`data/k_fluorescence.json`, xraydb):
  * Above 88.0 keV, a share P_K·ω_K = 0.771 of the weight absorbed in lead leaves as K x
    rays. Without it, the tier was down to **0.71 × GATE** for Tc-99m behind lead
    (0.84–0.93 elsewhere behind lead for Tc-99m and Lu-177).
  * GATE needs a small photon production cut. With a 1 m cut it suppresses these x rays
    even with de-excitation forced to ignore cuts.
* **Tests:** `tests/test_room_gate_layers.py`, with bounds fixed before the first runs:
  * within ×2 everywhere, the same bar as the earlier validation;
  * within 3 combined s.e. + 10 % where both codes are under 5 % s.e.;
  * median within 5 %.
* **Earlier campaign superseded:** the original one- and two-layer GATE check (research
  repository) used a 1 m photon cut, so neither code had Pb K x rays. The one/two-layer set
  above replaces it, with fluorescence on in both codes.
