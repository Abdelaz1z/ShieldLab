"""Write shieldlab/data/k_fluorescence.json: K-shell fluorescence data for the pure-element
shielding materials both Monte Carlo engines transport (lead).

Source: xraydb (Elam, Ravel & Sieber, Radiat. Phys. Chem. 63 (2002) 121; public domain), the same
library the slab Monte Carlo used directly. Stored so the app needs no xraydb at run time.
    edge_keV     K absorption edge
    jump_ratio   K-edge jump ratio J; P_K = (J - 1) / J is the K-shell share of photoabsorption
    fyield       K-shell fluorescence yield omega_K
    lines        the strongest K lines (keV, relative intensity)
Run: python tools/derive_k_fluorescence.py   (needs requirements-dev.txt)
"""
import json
from pathlib import Path

import xraydb

ELEMENTS = {"lead": "Pb"}
N_LINES = 8
OUT = Path(__file__).resolve().parents[1] / "shieldlab" / "data" / "k_fluorescence.json"


def main():
    data = {"_provenance": {"generator": "tools/derive_k_fluorescence.py",
                            "source": f"xraydb {xraydb.__version__} (Elam, Ravel & Sieber 2002)"}}
    for material, element in ELEMENTS.items():
        edge = xraydb.xray_edge(element, "K")
        lines = sorted(((l.energy / 1000.0, l.intensity) for l in xraydb.xray_lines(element, "K").values()),
                       key=lambda t: -t[1])[:N_LINES]
        data[material] = dict(element=element, edge_keV=edge.energy / 1000.0, jump_ratio=edge.jump_ratio,
                              fyield=edge.fyield, lines=[[round(e, 4), round(i, 6)] for e, i in lines])
    OUT.write_text(json.dumps(data, indent=1) + "\n")
    print(json.dumps(data, indent=1))


if __name__ == "__main__":
    main()
