# ShieldLab website design — Home v1 and v2

Source: the owner's claude.ai Design canvas "ShieldLab Website Design"
(https://claude.ai/artifact/TueuoBMZ5W1jUNwDFBuJd3), read on 2026-12-07.

| File | Artboard | Status |
|---|---|---|
| `Main.dc.html` | Website — Home (v1) | Superseded; kept for reference |
| `HomeV2.dc.html` | Website — Home (v2, bolder) | **Shipped** as `ui/home.py` (the app's landing page, `app.py`) |

The `.dc.html` files are Design Component pages: they load `./support.js` from the
canvas, so they do not render on their own outside the Design editor. Read them as
the design source; the screenshots below show the shipped page.

## Tokens carried into `ui/design_system.py`

| Token | Value | Use |
|---|---|---|
| `--sl-navy` / `--sl-ink` | `#102A43` | Headings, primary buttons, dark bands |
| `--sl-teal` | `#0B7285` | Accent, links, eyebrows (5.6:1 on white) |
| `--sl-ink-soft` | `#334E68` | Body copy (was `#3E566B`; darker, more contrast) |
| `--sl-line` | `#D9E2EC` | Decorative dividers only |
| `--sl-line-soft` | `#EEF1F4` | Row separators |
| `--sl-grid-line`, `--sl-paper` | `#E1E8EF`, `#F5F7FA` | Grid-paper hero |
| `--sl-night`, `--sl-night-line` | `#0B1F33`, `#16304A` | Dark grid bands |
| `--sl-flag-*` | `#FFF4D6` / `#5C3D00` / `#B7791F` | Flagged (review) rows |
| `--sl-font-sans` | IBM Plex Sans → Plex Sans Arabic | All text |
| `--sl-font-arabic` | IBM Plex Sans Arabic | RTL text |
| `--sl-font-mono` | IBM Plex Mono | Every figure (tabular) |

Form-control borders keep `--sl-border` (`#C4D1DC`), not `#D9E2EC`, because a control
boundary needs 3:1 against white (WCAG 1.4.11) and `#D9E2EC` gives about 1.3:1.

The three Plex families are **self-hosted** from `static/fonts/` (SIL OFL 1.1, licence
texts alongside, files from the `@fontsource` npm packages) and registered in
`.streamlit/config.toml` (`[[theme.fontFaces]]`, `enableStaticServing = true`). No
request goes to a third-party font service, and the page renders the same on an
offline hospital network.

## Section-by-section comparison with HomeV2

| HomeV2 section | Shipped | Gap found and how it was closed |
|---|---|---|
| Top nav (links, EN/العربية toggle, "Open ShieldLab") | Streamlit sidebar: workspaces + language switch | The app's sidebar is the navigation. The compact switch read "ع"; it now reads **العربية** as in the design, a clearer accessible name. |
| Hero: eyebrow, 3-line H1, lede, 2 CTAs | Same, plus a third CTA (Draw & Survey, a real workspace) | H1 was two lines ("Every barrier. Every opening." on one); now three, as designed. |
| App window: paths, plan, decision | Same layout, **real results** | The design showed **REVIEW REQUIRED** (duct). The sample project actually evaluates to **FAIL** in Check mode: the 2 mm Pb north window and east door transmit 4.5× and 2.1× their weekly goal; three walls are within 20 % of their goal and the duct is screening-tier (REVIEW); the open west side passes. The window now shows every path's real status (word + icon), a FAIL decision with the real ratios, and the failed openings crossed out on the plan. `tests/test_home_page.py` recomputes all of it from the engine. |
| Decision link "Export review package →" | "Open this room in Check mode →" | The design's link had no target in the app; it now jumps to the sample-project call to action, which does load the room. |
| Proof band (SRS 47 1034 mm, RG 8.39 4.53 mSv, 11 modalities) | Same | Verified, not changed: the engine gives 1034.09 mm (published 1033) and 4.534 mSv (published 4.53); the 11 families map to `ui/modality_config.MODALITIES`. Tested. |
| 01 Workspaces | Same | Model list now names the ANS-6.4.3 point-kernel model added in this PR. |
| 02 "Four answers. Never a quiet green." | Same | — |
| 03 Methods table + "Open the reference library →" | Same, two rows added, link added | Rows for the point kernel (ANSI/ANS-6.4.3, NUREG/CR-5740) and mixed-material barriers (NCRP 147 x_pre, Simpkin 2007); the radionuclide row now cites the steel derivation. The missing library link now opens `docs/DATA_SOURCES.md`. |
| 04 Bilingual | Same | — |
| 05 Safety & scope | Same | Anchor `#slh-scope` added for the footer link. |
| CTA "Open the sample PET uptake room" + 2 buttons | Same | Buttons were plain workspace links. **Open sample project** now loads `examples/pet_uptake_representative.json`, validated like an upload, straight into Room Designer in Check mode; **Start from scratch** opens an empty Room Designer. |
| Footer | Added | Was missing. |

Bug found while doing this: any project file with whole numbers (the bundled
example included) crashed Room Designer on load — `st.number_input` rejects an int
value with float bounds. `RoomDesign.from_json` now returns floats for float fields.

## Accessibility

* Status is never colour alone: every status has a word and a distinct shape
  (circle-check, triangle, crossed square, dashed circle); failed openings are
  crossed out on the plan.
* Text contrast ≥ 4.5:1 for every text colour in the page CSS
  (`tests/test_home_page.py::test_text_contrast_meets_wcag_aa`, and a guard test that
  fails if a new text colour is added without a contrast check).
* RTL: `dir="rtl"` on every section, logical CSS properties, numbers and units in
  `<bdi dir="ltr">` so "2 mm Pb" and "4.5×" stay intact inside Arabic text.
* No horizontal scroll at 390 px width in either language (checked in the browser).

## Screenshots

Taken from the running app (Streamlit 1.58, headless Chromium via Playwright):

* `screenshots/home_en.png`, `screenshots/home_ar.png` — 1440 px wide, full page
* `screenshots/home_en_phone.png`, `screenshots/home_ar_phone.png` — 390 px wide
