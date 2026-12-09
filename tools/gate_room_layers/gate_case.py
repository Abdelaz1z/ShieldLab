"""Run one room case in GATE 10 and print per-point air kerma per decay (Gy) with its s.e.

Input JSON: boxes [[lo, hi, g4material]] (m), source [x,y,z] (m), lines [[keV, yield]],
points [[x,y,z]] (m), radius_m, world_lo/world_hi (m), n (primaries), threads, seed.
Air kerma = photon track length in each air sphere x E x mu_en/rho(air) / V (the kerma factors
come from the case file, the same NIST table ShieldLab tallies with)."""
import json, math, sys
import numpy as np
import opengate as gate
import uproot

case = json.load(open(sys.argv[1]))
out_dir = sys.argv[2]
m, keV, cm = gate.g4_units.m, gate.g4_units.keV, gate.g4_units.cm

sim = gate.Simulation()
sim.random_seed = case["seed"]
sim.number_of_threads = case["threads"]
sim.output_dir = out_dir
sim.progress_bar = False
sim.verbose_level = gate.logger.NONE if hasattr(gate.logger, "NONE") else 0
wlo, whi = np.array(case["world_lo"]), np.array(case["world_hi"])
sim.world.size = list((whi - wlo) * 2.2 * m)
sim.world.material = "G4_AIR"
centre = (wlo + whi) / 2  # world is centred at the origin; boxes stay in room coordinates
for k, (lo, hi, mat) in enumerate(case["boxes"]):
    b = sim.add_volume("Box", f"b{k}")
    lo, hi = np.array(lo), np.array(hi)
    b.size = list((hi - lo) * m)
    b.translation = list((lo + hi) / 2 * m)
    b.material = mat
actors = []
for q, p in enumerate(case["points"]):
    s = sim.add_volume("Sphere", f"tally{q}")
    s.rmin, s.rmax = 0, case["radius_m"] * m
    s.translation = [c * m for c in p]
    s.material = "G4_AIR"
    a = sim.add_actor("PhaseSpaceActor", f"phsp{q}")
    a.attached_to = s.name
    a.steps_to_store = "entering"
    a.attributes = ["EventID", "KineticEnergy", "PrePosition", "PreDirection", "ParticleName"]
    a.output_filename = f"phsp{q}.root"
    actors.append(a)
stats = sim.add_actor("SimulationStatisticsActor", "stats")
src = sim.add_source("GenericSource", "src")
src.particle = "gamma"
src.position.type = "point"
src.position.translation = [c * m for c in case["source"]]
src.direction.type = "iso"
src.energy.type = "spectrum_discrete"
src.energy.spectrum_energies = [e * keV for e, _ in case["lines"]]
src.energy.spectrum_weights = [y for _, y in case["lines"]]
src.number_of_primaries = int(case["n"])
sim.physics_manager.physics_list_name = "G4EmStandardPhysics_option4"
for p in ("gamma", "electron", "positron"):
    setattr(sim.physics_manager.global_production_cuts, p, case.get("cut_m", {}).get(p, 1.0) * m)
if case.get("fluo", True):
    # atomic de-excitation (K x rays) regardless of the production cut
    sim.physics_manager.em_parameters.fluo = True
    sim.physics_manager.em_parameters.deexcitation_ignore_cut = True
sim.run()

n_total = int(stats.counts.events)
print("events", n_total, "time", stats.counts.get("duration", None) if hasattr(stats.counts, "get") else "")
ysum = sum(y for _, y in case["lines"])
lkf_e, lkf = np.array(case["kf_energy_keV"]), np.array(case["kf_keV_cm2_g"])
r_cm = case["radius_m"] * 100.0
vol = 4.0 / 3.0 * math.pi * r_cm ** 3
nb = 20
res = []
for q, (a, p) in enumerate(zip(actors, case["points"])):
    t = uproot.open(a.get_output_path())
    key = [k for k in t.keys() if "phsp" in k.lower()][0]
    d = t[key].arrays(library="np")
    g = d["ParticleName"] == "gamma"
    e = d["KineticEnergy"][g] / keV
    pos = np.stack([d[f"PrePosition_{c}"][g] for c in "XYZ"], 1) / cm
    u = np.stack([d[f"PreDirection_{c}"][g] for c in "XYZ"], 1)
    rel = pos - np.array(p) * 100.0
    chord = np.clip(-2.0 * np.sum(rel * u, 1), 0.0, 2 * r_cm)
    kf = np.exp(np.interp(np.log(e), np.log(lkf_e), np.log(lkf)))
    contrib = chord * kf / vol * 1.602176634e-16 * 1e3 * ysum   # Gy per decay x N
    batch = d["EventID"][g] % nb
    per = np.array([contrib[batch == b].sum() for b in range(nb)]) / (n_total / nb)
    res.append(dict(kerma_gy=float(per.mean()), se_gy=float(per.std(ddof=1) / math.sqrt(nb)), hits=int(g.sum())))
json.dump(dict(points=res, primaries=n_total), open(sys.argv[3], "w"), indent=1)
print(json.dumps(res))
