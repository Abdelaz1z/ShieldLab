---
title: ShieldLab
emoji: 🛡️
colorFrom: blue
colorTo: gray
sdk: docker
app_port: 8501
pinned: false
license: mit
---

# 🛡️ ShieldLab

**Photon shielding design & verification for medical radiation facilities**
X-ray · CT · dental panoramic · fluoroscopy · mammography · angiography · LINAC (Co-60 / 4–24 MV) · I-131 therapy · Tc-99m & F-18 nuclear medicine

Built for **Abdelaziz Habib** — Radiation Safety Officer (KSA), M.Sc. Radiation Protection, Cairo University.

> Given a **modality** and its **maximum energy**, a **distance** to the wall, an **occupancy**, and a **barrier built from one or more material layers** (mix lead, concrete, gypsum, steel, glass, wood, brick…), ShieldLab computes the **transmitted primary and scattered (secondary) radiation**, tells you whether it is **acceptable** against the chosen regulatory goal, and recommends the **required and preferred thicknesses** — with a **reference for every number**.

---

## 1. Install (Windows, Python 3.11 already present)

```powershell
py -3.11 -m pip install -r requirements.txt
```

To run the test suite as well, add the development dependencies:

```powershell
py -3.11 -m pip install -r requirements-dev.txt
```

## 2. Run the app

```powershell
py -3.11 -m streamlit run app.py
```

Your browser opens at `http://localhost:8501`. (The physics engine itself uses only the Python standard library; Streamlit/pandas/matplotlib are only for the interface and plots.)

For cloud deployments, install the complete `requirements.txt`, including the
`starlette==1.3.1` compatibility pin for Streamlit 1.58. Newer Starlette internals
break this Streamlit version's media responses and can prevent startup. After
changing dependencies, rebuild the hosted environment. CI tests Python 3.11
(Docker) and 3.14 (the current Streamlit Cloud runtime), including generated plan
images and downloadable reports in `tests/test_hosted_media.py`.

## 3. Use it (the wizard)

1. **Sidebar → Modality & Energy** — pick the facility/modality and its maximum energy (kVp / MV / radionuclide).
2. **Sidebar → Regulatory basis** — choose **NCRP** (weekly air-kerma goals) or **IAEA/Saudi NRRC** (annual constraints), the **area type** (controlled/uncontrolled) and the **occupancy factor T** (NCRP Table 4.1 guide). The design goal `P` is shown and **editable**.
3. **Inputs** — enter workload (patients/week, DLP, Gy/week, or mCi — editable defaults from NCRP 147 / Saudi SFDA NDRLs) and the **distances** (source→barrier).
4. **Barrier (mix materials)** — add/remove layers, each a material + thickness in mm.
5. **Results** — verdict (✅/❌), transmitted **total** and **scattered+leakage** dose, per-component breakdown, **required & preferred thickness** for each single material, lead/concrete **equivalents**, and a **transmission-vs-thickness plot**. Download an **HTML report** (print to PDF) for your design file.

---

## 4. How it works (method & references)

ShieldLab uses the **standard analytical formalism** prescribed by the references — the same method real shielding reports use and regulators accept (no Monte Carlo):

| Modality | Transmission model | Source data |
|----------|--------------------|-------------|
| Diagnostic X-ray, fluoro, mammo, dental, angio | **Archer** broad-beam `B(x)=[(1+β/α)e^{αγx}−β/α]^{−1/γ}` | NCRP 147 Tables B.1 (primary) & C.1 (secondary) |
| CT | exam-specific head/body DLP normalization, shielded with the **Archer** broad-beam secondary fit at the scanner kVp | NCRP 147 §5.5 / Table 5.2 / Table C.1; Saudi SFDA NDRLs |
| LINAC / Co-60 | **TVL** `n=x₁/TVL₁+(x−x₁)/TVLₑ, B=10⁻ⁿ` | IAEA SRS 47 Tables 4, 5, 8, 11 |
| I-131, Tc-99m, F-18, Lu-177 | broad-beam **TVL/HVL** (lead, concrete); **Archer** fits for steel derived from the ANS-6.4.3 point kernel over each ENSDF spectrum, held above TG-108 and cross-checked with IAEA SRS 47 Table 22 | Oumano et al. 2025; AAPM TG-108 (PET); NUREG/CR-5740; IAEA LiveChart; see `docs/DATA_SOURCES.md` |
| I-131 released-patient dose | RG 8.39 biokinetic integral (Eq. B-5) | NRC RG 8.39 |
| lead, steel, concrete, water where no broad-beam fit exists | **point kernel** `T=C·B(E,μx)·e^{−μx}`: ANS-6.4.3 Geometric-Progression exposure build-up `B`, μ without coherent scattering, Table 7 shield-tissue factor `C ≥ 1`. One representative energy, so it requires model review. | NUREG/CR-5740 (ANS-6.4.3 reference data, public domain); NIST μ/ρ |
| any other material | **μ/ρ**, narrow-beam `T=e^{−(μ/ρ)ρx}`; an exact-energy `buildup_tables` entry can supply a correction. Both require model review. | Existing NIST rows; generated mixtures use XrayDB/Elam |

Dose limits: **Saudi NRRC-R-01** (occupational 20 mSv/y, public 1 mSv/y) and **IAEA GSR Part 3**. Full bibliography is in the app's **References** tab and in [`shieldlab/data/references.json`](shieldlab/data/references.json).

**Validation** — the engine reproduces published worked examples (see `tests/`):
- IAEA SRS 47 Co-60 primary barrier → **1034 mm concrete** (report: 1033 mm)
- NRC RG 8.39 I-131 Example 2 → **4.53 mSv** (report: 4.53 mSv)

Run the tests (needs `requirements-dev.txt`, see §1):
```powershell
py -3.11 -m pytest
```

They also run on every push via [`.github/workflows/tests.yml`](.github/workflows/tests.yml).

---

## 5. Editing the model (everything is editable)

The whole model is data-driven. To change a number, edit the JSON in [`shieldlab/data/`](shieldlab/data/) — no code changes needed:

| File | Holds |
|------|-------|
| `references.json` | every citation (referenced by key from all other files) |
| `limits.json` | frameworks, design goals, occupancy factors |
| `archer_diagnostic.json` | NCRP 147 α/β/γ transmission parameters |
| `tvl_megavoltage.json` | SRS 47 TVLs, scatter fractions, patient transmission |
| `radionuclides.json` | nuclide TVL/HVL, Γ, I-131 biokinetics, PET method |
| `materials.json` | densities + NIST μ/ρ grids (add your own materials here) |
| `scatter.json` | secondary kerma, CT DLP defaults, ceiling scatter |
| `workloads.json` | patient numbers, primary kerma, Saudi NDRLs, LINAC defaults |

To add a **new material**: supply its density and a `mu_rho` grid in `materials.json`, with an energy grid and validity cap. `python tools/build_mu_rho.py --verify` compares selected Elam-generated points against existing NIST rows; it does not validate off-grid energies, other mixtures or a real construction product. Record absorption discontinuities in `absorption_edges_MeV`; interpolation across an unrepresented edge is unavailable. To add a **modality**: add an entry to `ui/modality_config.py`.

An optional `buildup_tables` list contains records with `energy_MeV`, `quantity` (currently `air_kerma`), `geometry`, `ref`, `mux` and `B`. Each grid must start at `(0, 1)`, have matching lengths, strictly increasing finite depths and finite factors at least one. Only an exact-energy match is used, without extrapolation. These corrections remain unvalidated (`PATH_BUILDUP`), not measured broad-beam fits; legacy unqualified arrays are rejected.

**Build-up factors that ship with the app.** `shieldlab/data/buildup_gp.json` holds the ANS-6.4.3 G-P exposure build-up coefficients for water, concrete, iron and lead, transcribed from the public-domain report NUREG/CR-5740 (OSTI 5441669) by `tools/extract_ans643.py`. `tests/test_gp_buildup.py` reproduces the report's own tabulated build-up factors (Table 3) at every listed energy and depth within its stated fit error, plus values read from the scanned pages. A material uses them through `buildup_medium` in `materials.json` (steel → iron). See [`docs/DATA_SOURCES.md`](docs/DATA_SOURCES.md) for how they are applied.

**The reference standards are not in this repository.** NCRP 147, IAEA SRS 47 and the rest are copyrighted publications; `references.json` names each publisher so you can obtain your own copy. Nothing is read from them at runtime — every number lives in the JSON datasets.

Project structure:
```
app.py                  Streamlit entry point
shieldlab/
  data_loader.py        cached JSON access + citation resolver
  data/*.json           PART 1 — all physics & regulatory data
  physics/              PART 2 — engine (transmission, beams, barriers, sources, solver)
  regulatory/limits.py  frameworks + pass/fail verdict
  report/report.py      PART 4 — HTML report export
ui/                     PART 3 — Streamlit screens
tests/                  PART 4 — validation tests
tools/                  data-extraction & check scripts (not needed at runtime)
PROGRESS.md             development log
```

---

## 6. Limitations (read the app's **Limitations** tab)

Photons only — **LINAC > 10 MV photoneutrons are not modelled** (warned, with guidance).

**Mixed-material barriers use a conservative equivalent-thickness envelope, checked by slab Monte Carlo.** Multiplying separate homogeneous fits restarts every layer on its fresh-beam curve, which under-states x-ray transmission through mixed materials (beam hardening) by 2× to over 100× against exact narrow-beam spectral attenuation. ShieldLab keeps the larger of that product and, for each constituent material, its broad-beam curve at the barrier's total equivalent thickness (each layer converted by matching its own transmission, as NCRP 147 converts preshielding into x_pre). For gamma rays the product stands; it is conservative against Kalos's two-layer build-up formula and published Monte Carlo multilayer build-up factors. A slab Monte Carlo (`tools/mc_mixed_barriers.py`, 460 two-layer and 495 three-layer cases) found the envelope up to 4.9 % low for x rays with a dense layer in front of a lighter one; that order now carries a ×1.15 margin, and every case is then at or above transport. Two or three layers of lead, gypsum, concrete or steel with 60–150 kVp x rays or Tc-99m, Lu-177, I-131, F-18 therefore no longer require model review; other mixed barriers still do. Nothing is validated by measurement. Adjacent same-material layers are merged after zero-thickness layers are removed. See `docs/DATA_SOURCES.md`.

**A numerical pass does not establish model validity.** CT, mixed-material barriers outside the Monte Carlo-checked set and generic attenuation paths cannot receive a compliance pass or material recommendation badges. A numerical exceedance remains FAIL; an estimate below the goal with unresolved model validity is REVIEW in the UI, HTML and PDF. Narrow-beam estimates omit scattered contributions, and the mean-energy proxy does not establish a guaranteed bound for a polyenergetic spectrum.

CT uses the upper tabulated secondary kVp (80→100, 100→100, 120→125, 140→150), explicitly recorded in calculation details. This is an approximation requiring independent scanner-specific validation; it is not a claim of a guaranteed conservative spectrum. Enter complete DLP, including repeat acquisitions. **A qualified expert must review any design used for construction.** See [the validation checklist](PHYSICS_REVIEW_CHECKLIST.md).
