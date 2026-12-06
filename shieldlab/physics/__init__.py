"""shieldlab.physics - the calculation engine (Part 2).

Modules:
    transmission.py - broad-beam transmission models (Archer, TVL, mu+buildup)
                      and the multi-layer barrier combiner.
    buildup.py      - ANS-6.4.3 exposure build-up factors (G-P form, NUREG/CR-5740).
    sources.py      - modality source terms (X-ray tube, CT, LINAC, radionuclide).
    barriers.py     - the layered-barrier object and transmitted-dose calculation.
    solver.py       - required- and preferred-thickness solvers.
"""
