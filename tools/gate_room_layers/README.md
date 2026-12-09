# GATE check of layered walls in the room Monte Carlo tier

This folder checks the room tier (`shieldlab/room/transport_mc.py`) against GATE 10 on walls of
one or two layers (`--set one_two`) and of three layers (the default set). Each command below
takes an optional trailing `--set one_two`:

1. `layers.py export <nuclide> <primaries> <threads> <seed> case.json` builds a 5 × 4 × 2.8 m room
   whose four walls have the layers of the chosen set (`WALLS`, `WALLS_12`). It writes the exact boxes `build_room`
   transports, the source, the photon lines, the tally spheres and the air kerma factors.
2. `gate_case.py case.json out_dir gate.json` runs that case in GATE 10 (opengate 10.1.2, Geant4
   11.4, `G4EmStandardPhysics_option4`, analog transport, fluorescence on, photon cut 0.1 mm, electron
   cut 1 m: a 1 m photon cut suppresses the Pb K x rays). The air kerma in each sphere is
   the photon track length × E × μen/ρ(air) / V, with the same NIST table ShieldLab uses.
3. `layers.py shieldlab <nuclide> sl.json` runs ShieldLab's room transport on the same boxes, with
   every material at its Geant4 density, so both codes see the same composition and mass.
4. `layers.py compare <folder>` writes `shieldlab/data/room_three_layer_gate.json`
   (`room_one_two_layer_gate.json` with `--set one_two`).

GATE needs `pip install opengate` in a separate environment and the Geant4 11.4 data sets. Where
cern.ch is unreachable, the same data sets are on conda-forge (`geant4-data-emlow` 8.8.0,
`-photonevaporation` 6.1.2, `-particlexs` 4.2.0, …); link them into
`opengate_core/geant4_data` under the folder names `opengate_core/g4DataSetup.py` expects
(G4NDL can be an empty folder: no neutrons are transported).
