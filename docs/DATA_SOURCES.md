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
