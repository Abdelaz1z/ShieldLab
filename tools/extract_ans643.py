"""Extract ANS-6.4.3 photon build-up data from the text layer of NUREG/CR-5740.

Source (public domain, US NRC contractor report):
    D. K. Trubey, "New Gamma-Ray Buildup Factor Data for Point Kernel Calculations:
    ANS-6.4.3 Standard Reference Data", NUREG/CR-5740, ORNL/RSIC-49/R1,
    Oak Ridge National Laboratory for the US Nuclear Regulatory Commission, August 1991.
    OSTI ID 5441669, https://www.osti.gov/biblio/5441669
    (full text: https://www.osti.gov/servlets/purl/5441669)

The PDF is a scanned report with an OCR text layer. It is not committed to this
repository; obtain it from OSTI and run

    pdftotext -layout NUREG-CR-5740.pdf nureg_cr_5740.txt
    python -I tools/extract_ans643.py nureg_cr_5740.txt --check
    python -I tools/extract_ans643.py nureg_cr_5740.txt --write

`--check` parses every table this project uses and cross-validates the G-P
coefficients (Table 5.1) against the report's own tabulated build-up factors
(Tables 3 and 4): a coefficient misread by the OCR shows up as a deviation far
beyond the maximum deviation the report states for that row. `--write` refreshes
`shieldlab/data/buildup_gp.json` and `tests/data/ans643_reference.json`.

Only numbers are read from the file; nothing in it is executed. OCR artefacts that
were found in this scan are repaired explicitly (see `_number`) and every repair
is reported, so a re-run on a different scan cannot pass silently.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_OUT = ROOT / "shieldlab" / "data" / "buildup_gp.json"
REFERENCE_OUT = ROOT / "tests" / "data" / "ans643_reference.json"

SOURCE = {
    "title": ("New Gamma-Ray Buildup Factor Data for Point Kernel Calculations: "
              "ANS-6.4.3 Standard Reference Data"),
    "report": "NUREG/CR-5740 (ORNL/RSIC-49/R1)",
    "author": "D. K. Trubey, Oak Ridge National Laboratory",
    "sponsor": "US Nuclear Regulatory Commission",
    "date": "August 1991",
    "osti_id": "5441669",
    "url": "https://www.osti.gov/biblio/5441669",
    "full_text": "https://www.osti.gov/servlets/purl/5441669",
    "status": "Public domain (US Government contractor report).",
}

# Media this project serves directly: report name -> key used in buildup_gp.json.
MEDIA = {"Water": "water", "Concrete": "concrete", "Iron": "iron", "Lead": "lead"}
MFP = [0.5, 1, 2, 3, 4, 5, 6, 7, 8, 10, 15, 20, 25, 30, 35, 40]

REPAIRS: list[str] = []
BLOCK_PROBLEMS: list[str] = []
NOTES: list[str] = []
PAGES: dict = {}


# ---------------------------------------------------------------------------
# number parsing with explicit OCR repairs
# ---------------------------------------------------------------------------

_DASHES = str.maketrans({"—": "-", "–": "-", "−": "-"})


def _clean(line: str) -> str:
    line = line.translate(_DASHES)
    # exponent split by a space or misread sign: 'E -01', 'E + 00', 'E-I-00', 'E-H'
    line = re.sub(r"E\s*-\s*I\s*-\s*(\d)", r"E+\1", line)
    line = re.sub(r"E\s*-\s*H\b", "E+1", line)
    line = re.sub(r"E\s+([+-])\s*(\d)", r"E\1\2", line)
    line = re.sub(r"E([+-])\s+(\d)", r"E\1\2", line)
    return line


def _number(token: str, context: str):
    """Parse one OCR'd number; return None (and log it) when it is unreadable."""
    raw = token
    token = token.strip().rstrip("%")
    fixed = token
    if fixed in ("I", "l", "!"):                                  # lone glyph for '1'
        fixed = "1"
    fixed = re.sub(r"(?<=\d)E[lI!]$", "E1", fixed)              # '1.08El' / '1.94E!'
    fixed = re.sub(r"(?<=\d)E[lI](?=\d)", "E1", fixed)
    fixed = re.sub(r"(?<=\d)[iIl.!:;]+$", "", fixed)             # stray trailing glyph
    fixed = re.sub(r"(?<=\d)I(?=E)", "1", fixed)                 # '1.81IE-01'
    fixed = fixed.replace(",", ".")
    try:
        value = float(fixed)
    except ValueError:
        REPAIRS.append(f"{context}: {raw!r} unreadable, cell skipped")
        return None
    if fixed != token:
        REPAIRS.append(f"{context}: {raw!r} -> {fixed!r}")
    return value


def _tokens(line: str) -> list[str]:
    line = _clean(line)
    # rejoin a mantissa separated from its exponent: '2.01 El', '3.61 E2', '1.81 IE-01'
    line = re.sub(r"(\d)\s+(E[lI1!]?[+-]?\d*\b)", r"\1\2", line)
    line = re.sub(r"(\d)\s+I(E[+-]?\d)", r"\g<1>1\2", line)
    return line.split()


def page_after(lines: list[str], index: int) -> str:
    """Report page of the block starting at `index`: the next page footer below it.

    pdftotext writes each page footer ('II-85', OCR'd as '11-85') after that page's
    text, so the first footer after a block names the page the block is printed on.
    """
    for text in lines[index:]:
        match = re.match(r"^\s*(?:II|11)-(\d+)\s*$", text)
        if match:
            return f"II-{match.group(1)}"
    return "unknown"


# ---------------------------------------------------------------------------
# Table 5.1: G-P coefficients
# ---------------------------------------------------------------------------

_GP_HEADER = re.compile(r"G-P (Energy Absorption|Exposure) Buildup Factor Coefficients")
_ROW_START = re.compile(r"^\s*\d+\.?\d*\s")


def parse_gp(lines: list[str]) -> dict:
    """{material: {'exposure'|'energy_absorption': [row, ...]}} from Table 5.1."""
    out: dict = {}
    i = 0
    while i < len(lines):
        match = _GP_HEADER.search(lines[i])
        if not match:
            i += 1
            continue
        response = "exposure" if match.group(1) == "Exposure" else "energy_absorption"
        j = i + 1
        while not lines[j].strip():
            j += 1
        material = lines[j].strip()
        PAGES[("5.1", material, response)] = page_after(lines, i)
        rows = []
        j += 1
        started = False
        while j < len(lines):
            text = lines[j]
            if _GP_HEADER.search(text) or "Table 5.2" in text:
                break
            if _ROW_START.match(text):
                toks = _tokens(text)
                values = [_number(t, f"5.1 {material} {response}") for t in toks]
                # E and the five coefficients must be read exactly; the deviation
                # columns are metadata and may be lost to the scan.
                if len(values) == 9 and None in values[:6]:
                    raise ValueError(f"Table 5.1 {material} {response}: unreadable {text!r}")
                if len(values) == 9:
                    rows.append(dict(zip(
                        ["E", "b", "c", "a", "Xk", "d", "max_dev_pct", "x_max", "st_dev_pct"],
                        values)))
                    started = True
                elif started and values:
                    raise ValueError(f"Table 5.1 {material} {response}: bad row {text!r}")
            elif started and re.search(r"II-\d+|11-\d+|Table", text):
                break
            j += 1
        out.setdefault(material, {})[response] = rows
        i = j
    return out


# ---------------------------------------------------------------------------
# Tables 3 and 4: tabulated build-up factors vs mfp
# ---------------------------------------------------------------------------

def parse_buildup_tables(lines: list[str], title: str) -> dict:
    """{material: {energy: [B at MFP...]}} for 'Exposure'/'Energy Absorption'."""
    out: dict = {}
    i = 0
    while i < len(lines):
        if lines[i].strip() != f"{title} Buildup Factors":
            i += 1
            continue
        j = i + 1
        while not lines[j].strip():
            j += 1
        material = lines[j].strip()
        PAGES[(title, material)] = page_after(lines, i)
        table = out.setdefault(material, {})
        j += 1
        # up to three sub-blocks, each 'R(mfp) e1 e2 ...' followed by 16 rows
        while j < len(lines):
            text = lines[j]
            if text.strip().startswith("Table") or f"{title} Buildup Factors" in text:
                break
            if text.strip().startswith("R(mfp)"):
                energies = [_number(e, f"{title} {material} header") for e in _tokens(text)[1:]]
                block = []
                k = j + 1
                broken = None in energies
                while len(block) < len(MFP) and k < len(lines):
                    row = lines[k]
                    if row.strip():
                        toks = _tokens(row)
                        vals = [_number(t, f"{title} {material} row {len(block)}")
                                for t in toks[1:]]
                        if len(vals) != len(energies):
                            broken = True
                        block.append(vals)
                    k += 1
                if broken:
                    BLOCK_PROBLEMS.append(f"{title} {material}: block at {energies} "
                                          "could not be aligned; skipped")
                else:
                    for col, energy in enumerate(energies):
                        table[energy] = [block[r][col] for r in range(len(MFP))]
                j = k
                continue
            j += 1
        i = j
    return out


# ---------------------------------------------------------------------------
# Tables 1a / 1b: mass attenuation coefficients without / with coherent scattering
# ---------------------------------------------------------------------------

# (table title fragment, header label) per medium. Pb sits in the La-U block of
# Table 1a/1b; the K-edge jumps make its neighbours look shifted, which is why the
# column is addressed from the right-hand end of each row (OCR debris such as
# '4. HOE-02' only ever appears in the columns to its left).
MU_COLUMNS = {
    "Water": "Water", "Concrete": "Concrete",
    "Iron": "26Fe", "Lead": "82Pb",
}


def parse_mu(lines: list[str], coherent: bool) -> dict:
    """{medium: {energy: mu/rho (cm2/g)}} from Table 1a (coherent=False) or 1b."""
    title = "(with coherent scattering)" if coherent else "(without coherent scattering)"
    out: dict = {}
    for i, text in enumerate(lines):
        if title not in text:
            continue
        j = i + 1
        while "E(MeV)" not in lines[j]:
            j += 1
        names = lines[j].split()[1:]
        wanted = {medium: label for medium, label in MU_COLUMNS.items() if label in names}
        if not wanted:
            continue
        for medium in wanted:
            PAGES[("1b" if coherent else "1a", medium)] = page_after(lines, i)
        j += 1
        while j < len(lines) and not lines[j].strip().startswith(("Table", "II-", "11-")):
            row = lines[j]
            if re.match(r"^\s*\d", row):
                toks = _tokens(row)
                energy = _number(toks[0], "1a/1b energy")
                for medium, label in wanted.items():
                    from_right = len(names) - names.index(label)
                    if len(toks) - 1 < len(names) and from_right > len(toks) - 1:
                        continue
                    value = _number(toks[-from_right], f"1{'b' if coherent else 'a'} {medium}")
                    if value is not None and energy is not None:
                        out.setdefault(medium, {})[energy] = value
            j += 1
    return out


# ---------------------------------------------------------------------------
# Table 7: shield-tissue interface correction factors
# ---------------------------------------------------------------------------

def parse_interface(lines: list[str]) -> dict:
    """{medium: {energy: C}}; C is checked against B_c / B_inf on the same row."""
    out: dict = {}
    for i, text in enumerate(lines):
        match = re.search(r"Correction Factors for (\w+) Medium", text)
        if not match:
            continue
        medium = {"Aluminium": "Aluminum"}.get(match.group(1), match.group(1))
        PAGES[("7", medium)] = page_after(lines, i)
        rows = {}
        j = i + 1
        while j < len(lines) and "Correction Factors for" not in lines[j] \
                and not lines[j].strip().startswith(("E = source", "Table")):
            toks = _tokens(lines[j])
            if len(toks) >= 8 and re.match(r"^\d+\.\d+$", toks[0]):
                energy = _number(toks[0], f"7 {medium}")
                b_inf = _number(toks[-4], f"7 {medium} B_inf")
                b_c = _number(toks[-2], f"7 {medium} B_c")
                c = _number(toks[-1], f"7 {medium} C")
                if None not in (energy, b_inf, b_c, c):
                    if abs(b_c / b_inf - c) > 0.02:
                        # Seen twice in the scan: lead 0.8 MeV prints B_c=2.236 where
                        # B_int x D_max/D_int = 2.328 gives the printed C=1.12, and
                        # water 0.06 MeV (C < 1, never applied). C is kept as printed.
                        NOTES.append(
                            f"Table 7 {medium} E={energy}: printed C={c}, B_c/B_inf="
                            f"{b_c / b_inf:.3f}; C kept as printed")
                    rows[energy] = c
            j += 1
        out[medium] = rows
    return out


# ---------------------------------------------------------------------------
# G-P formula (duplicated from shieldlab.physics.buildup on purpose, so the
# extraction check does not depend on the code it is used to validate)
# ---------------------------------------------------------------------------

def gp(x: float, b: float, c: float, a: float, xk: float, d: float) -> float:
    k = c * x ** a + d * (math.tanh(x / xk - 2) - math.tanh(-2)) / (1 - math.tanh(-2))
    if abs(k - 1) < 1e-12:
        return 1 + (b - 1) * x
    return 1 + (b - 1) * (k ** x - 1) / (k - 1)


def cross_check(gp_rows: list[dict], table: dict, label: str) -> list[str]:
    """Compare each G-P row with the tabulated values; return problems found."""
    problems = []
    for row in gp_rows:
        energy = row["E"]
        key = next((e for e in table if math.isclose(e, energy, rel_tol=1e-6)), None)
        if key is None:
            problems.append(f"{label} E={energy}: no tabulated column")
            continue
        worst = max(abs(gp(x, row["b"], row["c"], row["a"], row["Xk"], row["d"]) / bt - 1)
                    for x, bt in zip(MFP, table[key]) if bt is not None)
        # Tabulated values carry three significant figures (+-0.5 in the last digit,
        # up to 0.5 % at 1.00), and the report's own maximum deviation already
        # includes the fit error. A misread coefficient produces far larger errors.
        stated = row["max_dev_pct"] if row["max_dev_pct"] is not None else 5.0
        allowed = stated / 100 + 0.012
        if worst > allowed:
            problems.append(f"{label} E={energy}: max deviation {100 * worst:.2f}% "
                            f"> stated {row['max_dev_pct']}% (+1.2% rounding)")
    return problems


# ---------------------------------------------------------------------------
# outputs
# ---------------------------------------------------------------------------

def _sorted_pairs(mapping: dict) -> tuple[list, list]:
    keys = sorted(mapping)
    return keys, [mapping[k] for k in keys]


def build_outputs(gp_data, exposure, mu_nc, mu_coh, interface) -> tuple[dict, dict]:
    media = {}
    reference = {}
    for name, key in MEDIA.items():
        rows = gp_data[name]["exposure"]
        e_nc, v_nc = _sorted_pairs(mu_nc[name])
        e_wc, v_wc = _sorted_pairs(mu_coh[name])
        if e_nc != e_wc:
            raise ValueError(f"{name}: Tables 1a and 1b use different energies")
        c_e, c_v = _sorted_pairs(interface[name])
        media[key] = {
            "report_name": name,
            "gp_exposure": {
                "table": "5.1 (G-P Exposure Buildup Factor Coefficients)",
                "page": PAGES[("5.1", name, "exposure")],
                "energy_MeV": [r["E"] for r in rows],
                "b": [r["b"] for r in rows],
                "c": [r["c"] for r in rows],
                "a": [r["a"] for r in rows],
                "Xk": [r["Xk"] for r in rows],
                "d": [r["d"] for r in rows],
                "max_dev_pct": [r["max_dev_pct"] for r in rows],
                "x_max_mfp": [r["x_max"] for r in rows],
            },
            "mu_rho_cm2_g": {
                "table": "1a (without coherent scattering) and 1b (with coherent scattering)",
                "pages": [PAGES[("1a", name)], PAGES[("1b", name)]],
                "energy_MeV": e_nc,
                "without_coherent": v_nc,
                "with_coherent": v_wc,
            },
            "interface_correction": {
                "table": "7 (Shield-Tissue Interface Correction Factors, column C)",
                "page": PAGES[("7", name)],
                "energy_MeV": c_e,
                "C": c_v,
            },
        }
        table = exposure[name]
        reference[key] = {
            "table": "3 (Exposure Buildup Factors)",
            "page": PAGES[("Exposure", name)],
            "values": {f"{e:g}": table[e] for e in sorted(table)},
        }
    data = {
        "_comment": (
            "ANS-6.4.3 photon exposure build-up factors in Geometric-Progression form, "
            "transcribed from the public-domain report NUREG/CR-5740 by "
            "tools/extract_ans643.py and cross-checked by that script and by "
            "tests/test_gp_buildup.py against the report's own tabulated build-up "
            "factors (Table 3). Do not edit by hand: re-run the extractor."
        ),
        "source": SOURCE,
        "formula": {
            "reference": ("Y. Harima, Y. Sakamoto, S. Tanaka, M. Kawai, 'Validity of the "
                          "geometric-progression formula in approximating gamma-ray buildup "
                          "factors', Nucl. Sci. Eng. 94, 24-35 (1986); NUREG/CR-5740 Eqs. 2-3."),
            "B": "1 + (b-1)(K^x - 1)/(K - 1) for K != 1; 1 + (b-1)x for K = 1",
            "K": "c x^a + d [tanh(x/Xk - 2) - tanh(-2)] / [1 - tanh(-2)]",
            "x": "source-detector distance in mean free paths at the source energy",
        },
        "quantity": ("Exposure (air-kerma) build-up factor for a point isotropic source in an "
                     "infinite homogeneous medium."),
        "mfp_range": [0.0, 40.0],
        "application": {
            "mfp_basis": ("Mean free paths use the attenuation coefficient WITHOUT coherent "
                          "scattering (standard Section 4.1, Table 1a): the build-up factors "
                          "were computed without it."),
            "interface_correction": ("Table 7 shield-tissue interface factor C multiplies the "
                                     "infinite-medium exposure build-up factor (standard Section "
                                     "4.2, radiation-protection use). C is never taken below 1."),
            "coherent_correction": ("Table 8 coherent-scattering corrections are optional "
                                    "('may be made') and mostly below 1 at depth; they are "
                                    "not applied, which keeps the estimate conservative."),
        },
        "media": media,
    }
    ref = {
        "_comment": ("Tabulated ANS-6.4.3 exposure build-up factors (NUREG/CR-5740 Table 3) "
                     "used by tests/test_gp_buildup.py to validate the G-P coefficients. "
                     "Generated by tools/extract_ans643.py; do not edit by hand."),
        "source": SOURCE,
        "mfp": MFP,
        "media": reference,
    }
    return data, ref


def _dump(obj, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("text", type=Path, help="pdftotext -layout output of NUREG/CR-5740")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)

    lines = args.text.read_text(encoding="utf-8", errors="replace").splitlines()
    gp_data = parse_gp(lines)
    exposure = parse_buildup_tables(lines, "Exposure")
    absorption = parse_buildup_tables(lines, "Energy Absorption")
    mu_nc = parse_mu(lines, coherent=False)
    mu_coh = parse_mu(lines, coherent=True)
    interface = parse_interface(lines)

    problems: list[str] = []
    checked = 0
    for material, responses in gp_data.items():
        for response, rows in responses.items():
            table = (exposure if response == "exposure" else absorption).get(material)
            if table is None:
                continue
            problems += cross_check(rows, table, f"{material}/{response}")
            checked += len(rows)
    print(f"G-P rows parsed: {sum(len(r) for m in gp_data.values() for r in m.values())}; "
          f"cross-checked against Tables 3/4: {checked}")
    for repair in REPAIRS:
        print("  OCR repair:", repair)
    for problem in BLOCK_PROBLEMS:
        print("  skipped block:", problem)
    for note in NOTES:
        print("  note:", note)
    shipped = [p for p in problems if p.split("/")[0] in MEDIA and "/exposure" in p]
    for problem in problems:
        print("  PROBLEM (shipped):" if problem in shipped else "  note (not shipped):",
              problem)
    if shipped:
        print("Problems in a shipped medium; nothing written.")
        return 1
    if args.write:
        data, ref = build_outputs(gp_data, exposure, mu_nc, mu_coh, interface)
        _dump(data, DATA_OUT)
        _dump(ref, REFERENCE_OUT)
        print(f"wrote {DATA_OUT.relative_to(ROOT)} and {REFERENCE_OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
