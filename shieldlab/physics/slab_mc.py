"""Monte Carlo photon transport for barrier validation: parallel slabs and an infinite medium.

Purpose: measure the broad-beam transmission of MIXED barriers (lead + gypsum, lead + concrete,
steel + concrete, ...) so the analytic rules the app uses for them -- the product of single-layer
factors and the equivalent-thickness envelope in `barriers.envelope_transmission` -- can be
checked against transport rather than against each other. It is a validation engine: the app
never runs it.

Physics (shared with the room tier, `shieldlab.room.transport_mc`): the same cross-section tables
(`shieldlab/data/transport_tables.npz`), incoherent scattering by Klein-Nishina x S(x) with the
Compton energy, coherent scattering by Thomson x F(x)^2, photoelectric absorption by implicit
capture, air kerma from the NIST dry-air mu_en/rho table. Added here:

* K-shell fluorescence of lead (Pb K edge, fluorescence yield, jump ratio and K-line energies and
  intensities from xraydb, Elam/Ravel/Sieber). The other table materials' K lines (Ca 3.7 keV,
  Fe 6.4 keV, S 2.3 keV, Si 1.7 keV) lie below the 10 keV transport cut-off, so they are
  absorbed locally either way; barite (Ba K, 32-37 keV) is refused rather than mis-modelled.
* `coherent=False` removes coherent scattering altogether, which is the ANS-6.4.3 convention
  the G-P build-up factors are defined in (mfp without coherent scattering).

No electrons, no bremsstrahlung, no pair production, no L-shell fluorescence (Pb L lines,
10-15 keV, are absorbed within microns). The tables carry every partial cross section only up
to `E_MAX_KEV` (794.5 keV); higher energies are refused.

Geometries and estimators
* `slab_transmission`: a pencil beam at normal incidence on infinite parallel slabs. The air
  kerma it scores over the whole exit plane equals, by reciprocity, the kerma at a point on the
  exit face of a broad parallel beam -- the infinite-field broad-beam transmission, the largest
  build-up any finite field can give. Surface-crossing estimator, kerma factor / |cos|, with the
  usual grazing treatment (|cos| < 0.1 scores 2/0.1, exact for a flux isotropic near grazing).
  The uncollided part is computed exactly; only collided photons are scored.
* `point_buildup`: a point isotropic source in an infinite homogeneous medium, crossing
  estimator on spheres -- the geometry of the ANS-6.4.3 build-up factors it is validated against.

Variance reduction: importance splitting/roulette on planes (or spheres) placed every halving of
the expected uncollided population, implicit capture, weight roulette. Every one is unbiased.
Each batch has its own counter-based random stream, so a result is reproducible for a seed
regardless of thread scheduling.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Sequence

import numpy as np

from shieldlab.room import transport_mc as tm

SMAX = 4096                 # per-history particle stack
MU_CUT = 0.1                # grazing threshold of the surface-crossing estimator
N_LINES = 8                 # fluorescence line slots per material
W_MIN = 1e-3                # weight roulette threshold (relative to the importance level)

# K lines below the 10 keV transport cut-off: their fluorescence is local absorption anyway.
NO_K_FLUORESCENCE = frozenset({"air", "concrete", "steel", "gypsum", "brick"})
K_FLUORESCENT = {"lead": "Pb"}


def _table_limit() -> float:
    """Highest grid energy at which every material carries every partial cross section."""
    raw = np.load(tm.TABLES)
    ok = (raw["l_inc"] > -600) & (raw["l_coh"] > -600) & (raw["l_pe"] > -600)
    last = int(np.argmin(ok.all(axis=0))) - 1
    return float(tm.E_GRID[last])


E_MAX_KEV = _table_limit() if tm.TABLES.exists() else 0.0


def k_fluorescence(material: str) -> tuple[float, float, list[tuple[float, float]]]:
    """(K edge keV, P_K * omega_K, [(line keV, relative intensity)]) for a pure-element material.

    P_K = (J - 1) / J is the K-shell share of photoabsorption above the edge (jump ratio J).
    """
    import xraydb   # development dependency (requirements-dev.txt)

    element = K_FLUORESCENT[material]
    edge = xraydb.xray_edge(element, "K")
    lines = [(line.energy / 1000.0, line.intensity) for line in xraydb.xray_lines(element, "K").values()]
    lines = sorted(lines, key=lambda t: -t[1])[:N_LINES]
    p_k = (edge.jump_ratio - 1.0) / edge.jump_ratio
    return edge.energy / 1000.0, p_k * edge.fyield, lines


def _fluorescence_arrays(materials: Sequence[str], fluorescence: bool):
    n = len(materials)
    edge = np.full(n, np.inf)
    yld = np.zeros(n)
    fe = np.zeros((n, N_LINES))
    fcdf = np.ones((n, N_LINES))
    for m, name in enumerate(materials):
        if name in K_FLUORESCENT:
            if not fluorescence:
                continue
            e_k, y, lines = k_fluorescence(name)
            edge[m], yld[m] = e_k, y
            w = np.array([i for _, i in lines])
            fe[m, :len(lines)] = [e for e, _ in lines]
            fcdf[m, :len(lines)] = np.cumsum(w) / w.sum()
            fcdf[m, len(lines) - 1:] = 1.0
        elif name not in NO_K_FLUORESCENCE:
            raise ValueError(f"K fluorescence of {name!r} is not modelled; it is not supported here")
    return edge, yld, fe, fcdf


N_EDGES = 6


def _edge_array(materials: Sequence[str]) -> np.ndarray:
    """Absorption edges (keV) inside the table range, per material, from materials.json; 0 = none."""
    from shieldlab import data_loader as dl

    library = dl.materials()["materials"]
    out = np.zeros((len(materials), N_EDGES))
    for m, name in enumerate(materials):
        edges = [1000.0 * e for e in (library.get(name) or {}).get("absorption_edges_MeV", [])
                 if tm.E_MIN < 1000.0 * e < E_MAX_KEV]
        out[m, :len(edges)] = sorted(edges)[:N_EDGES]
    return out


_TABLE_CACHE: dict = {}


def _tables(densities: dict, fluorescence: bool) -> dict:
    key = (tuple(densities.items()), fluorescence)
    if key not in _TABLE_CACHE:
        t = tm.load_tables(densities)
        t["fl"] = _fluorescence_arrays(list(densities), fluorescence)
        t["edges"] = _edge_array(list(densities))
        _TABLE_CACHE[key] = t
    return _TABLE_CACHE[key]


# ------------------------------------------------------------------ numba kernels
@tm._njit()
def _log_pe(l_pe, edges, m, i, f, e):
    """ln mu_pe, log-log in the table, but never interpolated across an absorption edge: inside a
    grid interval that holds an edge, extrapolate from the two points on the photon's side."""
    lo = math.exp(tm.LOG_E_MIN + i * (tm.LOG_E_MAX - tm.LOG_E_MIN) / (tm.N_E - 1))
    hi = math.exp(tm.LOG_E_MIN + (i + 1) * (tm.LOG_E_MAX - tm.LOG_E_MIN) / (tm.N_E - 1))
    for k in range(edges.shape[1]):
        edge = edges[m, k]
        if lo < edge <= hi:
            if e < edge and i >= 1:
                return l_pe[m, i] + f * (l_pe[m, i] - l_pe[m, i - 1])
            if e >= edge and i + 2 < tm.N_E:
                return l_pe[m, i + 1] + (f - 1.0) * (l_pe[m, i + 2] - l_pe[m, i + 1])
    return l_pe[m, i] + f * (l_pe[m, i + 1] - l_pe[m, i])


@tm._njit()
def _parts(l_inc, l_coh, l_pe, edges, m, e, coherent):
    i, f = tm._eidx(e)
    s_inc = tm._lerp(l_inc, m, i, f)
    s_coh = tm._lerp(l_coh, m, i, f) if coherent else 0.0
    s_pe = math.exp(_log_pe(l_pe, edges, m, i, f, e))
    return s_inc, s_coh, s_pe, i, f


@tm._njit()
def _line(state, fe, fcdf, m):
    r = tm._rand(state)
    k = 0
    while fcdf[m, k] < r:
        k += 1
    return fe[m, k]


@tm._njit()
def _scatter_angle(state, cdf_inc, cdf_coh, m, i, f, s_inc, s_coh, e):
    """Sample incoherent or coherent scattering; returns (cos theta, new energy)."""
    if tm._rand(state) * (s_inc + s_coh) < s_inc:
        cos_t = math.cos(tm._sample_theta(cdf_inc, m, i, f, tm._rand(state)))
        return cos_t, e / (1.0 + e / 511.0 * (1.0 - cos_t))
    return math.cos(tm._sample_theta(cdf_coh, m, i, f, tm._rand(state))), e




@tm._njit()
def _seed(seed, bt):
    return np.array([np.uint64(seed) * np.uint64(2654435761) + np.uint64(bt) * np.uint64(0x632BE59BD9B4E019)],
                    dtype=np.uint64)


@tm._njit(parallel=True)
def _slab(seg_lo, seg_hi, seg_mat, seg_imp, l_inc, l_coh, l_pe, edges, l_kf, cdf_inc, cdf_coh,
          fl_edge, fl_yield, fl_e, fl_cdf, src_e, src_cdf, src_w, n_batches, per_batch, seed, coherent):
    """Collided air kerma behind the slabs per source photon (already divided by the incident kerma
    through src_w), per batch; and the count of stack overflows (must be zero)."""
    n_seg = seg_lo.shape[0]
    out = np.zeros(n_batches)
    lost = np.zeros(n_batches)
    for bt in tm._prange(n_batches):
        state = _seed(seed, bt)
        sz, smu, se, sw = np.empty(SMAX), np.empty(SMAX), np.empty(SMAX), np.empty(SMAX)
        sseg = np.empty(SMAX, dtype=np.int64)
        scol = np.empty(SMAX, dtype=np.bool_)
        tally = 0.0
        for _ in range(per_batch):
            r = tm._rand(state)
            k = 0
            while src_cdf[k] < r:
                k += 1
            hw = src_w[k]
            n = 0
            sz[0], smu[0], se[0], sw[0], sseg[0], scol[0] = 0.0, 1.0, src_e[k], 1.0, 0, False
            n = 1
            while n > 0:
                n -= 1
                z, mu, e, w, seg, collided = sz[n], smu[n], se[n], sw[n], sseg[n], scol[n]
                alive = True
                while alive:
                    tau = -math.log(1.0 - tm._rand(state))
                    # fly to the next collision, splitting/rouletting at importance planes
                    while True:
                        m = seg_mat[seg]
                        s_inc, s_coh, s_pe, i, f = _parts(l_inc, l_coh, l_pe, edges, m, e, coherent)
                        st = s_inc + s_coh + s_pe
                        if mu > 0.0:
                            d = (seg_hi[seg] - z) / mu
                        elif mu < 0.0:
                            d = (seg_lo[seg] - z) / mu
                        else:
                            d = 1e30
                        if tau < st * d:
                            z += mu * tau / st
                            break
                        tau -= st * d
                        if mu > 0.0:
                            z = seg_hi[seg]
                            nxt = seg + 1
                        else:
                            z = seg_lo[seg]
                            nxt = seg - 1
                        if nxt >= n_seg:
                            if collided:
                                inv = 1.0 / mu if mu >= MU_CUT else 2.0 / MU_CUT
                                tally += hw * w * tm._kf(l_kf, e) * inv
                            alive = False
                            break
                        if nxt < 0:
                            alive = False
                            break
                        ratio = seg_imp[nxt] / seg_imp[seg]
                        seg = nxt
                        if ratio > 1.0:
                            copies = int(ratio + 0.5)
                            if n + copies - 1 <= SMAX:
                                w /= copies
                                for _c in range(copies - 1):
                                    sz[n], smu[n], se[n], sw[n], sseg[n], scol[n] = z, mu, e, w, seg, collided
                                    n += 1
                            else:
                                lost[bt] += 1
                        elif ratio < 1.0:
                            if tm._rand(state) < ratio:
                                w /= ratio
                            else:
                                alive = False
                                break
                    if not alive:
                        break
                    # collision: implicit capture, K fluorescence, scattering
                    collided = True
                    p_abs = s_pe / st
                    if e > fl_edge[m] and fl_yield[m] > 0.0:
                        if n < SMAX:
                            sz[n], smu[n], se[n] = z, 2.0 * tm._rand(state) - 1.0, _line(state, fl_e, fl_cdf, m)
                            sw[n], sseg[n], scol[n] = w * p_abs * fl_yield[m], seg, True
                            n += 1
                        else:
                            lost[bt] += 1
                    w *= 1.0 - p_abs
                    cos_t, e = _scatter_angle(state, cdf_inc, cdf_coh, m, i, f, s_inc, s_coh, e)
                    sin_t = math.sqrt(max(0.0, 1.0 - cos_t * cos_t))
                    mu = mu * cos_t + math.sqrt(max(0.0, 1.0 - mu * mu)) * sin_t * math.cos(2.0 * math.pi * tm._rand(state))
                    mu = min(1.0, max(-1.0, mu))
                    if e < tm.E_MIN:
                        alive = False
                    elif w * seg_imp[seg] < W_MIN:
                        if tm._rand(state) < 0.1:
                            w *= 10.0
                        else:
                            alive = False
        out[bt] = tally / per_batch
    return out, lost


@tm._njit()
def _crossings(p, u, radius, t_max, t_hits):
    """Distances t in (0, t_max] at which p + t u crosses the sphere |x| = radius; returns the count."""
    b = p[0] * u[0] + p[1] * u[1] + p[2] * u[2]
    c = p[0] * p[0] + p[1] * p[1] + p[2] * p[2] - radius * radius
    disc = b * b - c
    k = 0
    if disc <= 0.0:
        return 0
    q = math.sqrt(disc)
    for t in (-b - q, -b + q):
        if 1e-9 * radius < t <= t_max:
            t_hits[k] = t
            k += 1
    return k


@tm._njit(parallel=True)
def _point(l_inc, l_coh, l_pe, edges, l_kf, cdf_inc, cdf_coh, fl_edge, fl_yield, fl_e, fl_cdf,
           e0, r_split, r_det, r_kill, n_batches, per_batch, seed, coherent):
    """Collided air kerma (keV/g per source photon) on each detector sphere, per batch."""
    nd = r_det.shape[0]
    ns = r_split.shape[0]
    out = np.zeros((n_batches, nd))
    lost = np.zeros(n_batches)
    for bt in tm._prange(n_batches):
        state = _seed(seed, bt)
        sp, su = np.empty((SMAX, 3)), np.empty((SMAX, 3))
        se, sw = np.empty(SMAX), np.empty(SMAX)
        scol = np.empty(SMAX, dtype=np.bool_)
        p, u, u2 = np.empty(3), np.empty(3), np.empty(3)
        hits = np.empty(2)
        tally = np.zeros(nd)
        for _ in range(per_batch):
            cz = 2.0 * tm._rand(state) - 1.0
            ph = 2.0 * math.pi * tm._rand(state)
            sn = math.sqrt(1.0 - cz * cz)
            sp[0, 0], sp[0, 1], sp[0, 2] = 0.0, 0.0, 0.0
            su[0, 0], su[0, 1], su[0, 2] = sn * math.cos(ph), sn * math.sin(ph), cz
            se[0], sw[0], scol[0] = e0, 1.0, False
            n = 1
            while n > 0:
                n -= 1
                p[:] = sp[n]
                u[:] = su[n]
                e, w, collided = se[n], sw[n], scol[n]
                alive = True
                while alive:
                    s_inc, s_coh, s_pe, i, f = _parts(l_inc, l_coh, l_pe, edges, 0, e, coherent)
                    st = s_inc + s_coh + s_pe
                    s = -math.log(1.0 - tm._rand(state)) / st
                    # the first splitting-sphere crossing cuts the flight short; only the spheres
                    # just inside and just outside the photon can be crossed first
                    rr = math.sqrt(p[0] * p[0] + p[1] * p[1] + p[2] * p[2])
                    j0 = 0
                    while j0 < ns and r_split[j0] <= rr:
                        j0 += 1
                    t_end, j_split = s, -1
                    for j in (j0 - 1, j0):
                        if 0 <= j < ns:
                            for h in range(_crossings(p, u, r_split[j], t_end, hits)):
                                if hits[h] < t_end:
                                    t_end, j_split = hits[h], j
                    if collided:
                        for j in range(nd):
                            for h in range(_crossings(p, u, r_det[j], t_end, hits)):
                                t = hits[h]
                                cosr = abs(p[0] * u[0] + p[1] * u[1] + p[2] * u[2] + t) / r_det[j]
                                inv = 1.0 / cosr if cosr >= MU_CUT else 2.0 / MU_CUT
                                tally[j] += w * tm._kf(l_kf, e) * inv / (4.0 * math.pi * r_det[j] * r_det[j])
                    outward = (p[0] * u[0] + p[1] * u[1] + p[2] * u[2] + t_end) > 0.0
                    for c3 in range(3):
                        p[c3] += t_end * u[c3]
                    if j_split >= 0:
                        if outward:
                            if n < SMAX:
                                w *= 0.5
                                sp[n] = p
                                su[n] = u
                                se[n], sw[n], scol[n] = e, w, collided
                                n += 1
                            else:
                                lost[bt] += 1
                        elif tm._rand(state) < 0.5:
                            w *= 2.0
                        else:
                            alive = False
                        continue
                    if p[0] * p[0] + p[1] * p[1] + p[2] * p[2] > r_kill * r_kill:
                        alive = False
                        continue
                    collided = True
                    p_abs = s_pe / st
                    if e > fl_edge[0] and fl_yield[0] > 0.0:
                        if n < SMAX:
                            cz = 2.0 * tm._rand(state) - 1.0
                            ph = 2.0 * math.pi * tm._rand(state)
                            sn = math.sqrt(1.0 - cz * cz)
                            sp[n] = p
                            su[n, 0], su[n, 1], su[n, 2] = sn * math.cos(ph), sn * math.sin(ph), cz
                            se[n], sw[n], scol[n] = _line(state, fl_e, fl_cdf, 0), w * p_abs * fl_yield[0], True
                            n += 1
                        else:
                            lost[bt] += 1
                    w *= 1.0 - p_abs
                    cos_t, e = _scatter_angle(state, cdf_inc, cdf_coh, 0, i, f, s_inc, s_coh, e)
                    tm._rotate(u, cos_t, 2.0 * math.pi * tm._rand(state), u2)
                    u[:] = u2
                    if e < tm.E_MIN:
                        alive = False
                        continue
                    rr = math.sqrt(p[0] * p[0] + p[1] * p[1] + p[2] * p[2])
                    level = 0
                    while level < ns and r_split[level] < rr:
                        level += 1
                    if w * 2.0 ** level < W_MIN:
                        if tm._rand(state) < 0.1:
                            w *= 10.0
                        else:
                            alive = False
        for j in range(nd):
            out[bt, j] = tally[j] / per_batch
    return out, lost


# ------------------------------------------------------------------ public
@dataclass(frozen=True)
class McResult:
    value: float            # transmission (slab) or build-up factor (point)
    se: float               # one standard error (between batches)
    uncollided: float       # the exact uncollided part of `value`
    histories: int

    @property
    def rel_se(self) -> float:
        return self.se / self.value if self.value > 0 else math.inf


def app_density(material: str) -> float:
    """g/cm3, from the app's material library (the density every analytic path uses)."""
    from shieldlab import data_loader as dl

    return dl.materials()["materials"][material]["density_kg_m3"] / 1000.0


def _mu(t: dict, m: int, energy_keV: np.ndarray, coherent: bool) -> np.ndarray:
    """Linear attenuation (1/cm) from the partial tables, interpolated exactly as the kernels do."""
    energy_keV = np.asarray(energy_keV, float)
    x = (np.log(energy_keV) - tm.LOG_E_MIN) / (tm.LOG_E_MAX - tm.LOG_E_MIN) * (tm.N_E - 1)
    grid = np.arange(tm.N_E)
    pe = np.empty_like(energy_keV)
    for k, (e, xk) in enumerate(zip(energy_keV.ravel(), x.ravel())):
        i = min(max(int(xk), 0), tm.N_E - 2)
        pe.flat[k] = math.exp(_log_pe(t["l_pe"], t["edges"], m, i, min(max(xk - i, 0.0), 1.0), e))
    total = np.exp(np.interp(x, grid, t["l_inc"][m])) + pe
    if coherent:
        total = total + np.exp(np.interp(x, grid, t["l_coh"][m]))
    return total


def _kf(t: dict, energy_keV: np.ndarray) -> np.ndarray:
    x = (np.log(energy_keV) - tm.LOG_E_MIN) / (tm.LOG_E_MAX - tm.LOG_E_MIN) * (tm.N_F - 1)
    return np.exp(np.interp(x, np.arange(tm.N_F), t["l_kf"]))


def _check_energies(energy_keV: np.ndarray) -> None:
    if energy_keV.min() < tm.E_MIN or energy_keV.max() > E_MAX_KEV:
        raise ValueError(f"energies must lie in {tm.E_MIN:g}-{E_MAX_KEV:.1f} keV (transport table range)")


def _planes(layers_cm, mus, q, max_planes=60):
    """Depths (cm) at which the expected uncollided population of the sampled spectrum halves."""
    edges = np.concatenate([[0.0], np.cumsum([t for t in layers_cm])])
    z, tau = [0.0], [np.zeros_like(q)]
    for k, t in enumerate(layers_cm):
        zz = np.linspace(0.0, t, 400)[1:]
        z.extend(edges[k] + zz)
        tau.extend(tau_k for tau_k in tau[-1] + np.outer(zz, mus[k]))
    z = np.array(z)
    pop = np.array([float(np.dot(q, np.exp(-tk))) for tk in tau])
    planes, level = [], 1
    for j in range(1, len(z)):
        while pop[j] <= 2.0 ** -level and level <= max_planes:
            f = (math.log(pop[j - 1]) + level * math.log(2.0)) / (math.log(pop[j - 1]) - math.log(pop[j]))
            planes.append(z[j - 1] + f * (z[j] - z[j - 1]))
            level += 1
    return [p for p in planes if 1e-9 < p < edges[-1] - 1e-9], edges


def narrow_beam(layers: Sequence[tuple[str, float]], energy_keV, fluence, *, coherent: bool = True,
                densities: dict | None = None) -> float:
    """Exact uncollided (narrow-beam) air-kerma transmission from the same tables -- the part
    `slab_transmission` computes deterministically."""
    energy = np.atleast_1d(np.asarray(energy_keV, float))
    phi = np.broadcast_to(np.asarray(fluence, float), energy.shape).astype(float)
    _check_energies(energy)
    layers = [(m, float(x)) for m, x in layers if x > 0]
    names = list(dict.fromkeys(m for m, _ in layers)) or ["concrete"]
    t = _tables({m: (densities or {}).get(m) or app_density(m) for m in names}, False)
    kf = _kf(t, energy)
    tau = sum((_mu(t, names.index(m), energy, coherent) * x / 10.0 for m, x in layers), np.zeros_like(energy))
    return float(np.dot(phi * kf, np.exp(-tau)) / np.dot(phi, kf))


def slab_transmission(layers: Sequence[tuple[str, float]], energy_keV, fluence, *, n: int = 200_000,
                      seed: int = 1, n_batches: int = 64, coherent: bool = True, fluorescence: bool = True,
                      densities: dict | None = None) -> McResult:
    """Infinite-field broad-beam air-kerma transmission of parallel slabs, beam at normal incidence.

    layers: [(material, thickness_mm), ...] in beam order; energy_keV/fluence: the incident photon
    spectrum (relative photons per energy point). Densities default to the app's library.
    """
    energy = np.atleast_1d(np.asarray(energy_keV, float))
    phi = np.broadcast_to(np.asarray(fluence, float), energy.shape).astype(float)
    _check_energies(energy)
    layers = [(m, float(x)) for m, x in layers if x > 0]
    if not layers:
        return McResult(1.0, 0.0, 1.0, 0)
    names = list(dict.fromkeys(m for m, _ in layers))
    rho = {m: (densities or {}).get(m) or app_density(m) for m in names}
    t = _tables(rho, fluorescence)
    kf = _kf(t, energy)
    p_kerma = phi * kf / np.dot(phi, kf)
    mats = [names.index(m) for m, _ in layers]
    thick_cm = [x / 10.0 for _, x in layers]
    mus = [_mu(t, m, energy, coherent) for m in mats]
    tau = sum(mu * x for mu, x in zip(mus, thick_cm))
    unc = float(np.dot(p_kerma, np.exp(-tau)))
    # sample source energies where they transmit; 10 % of the samples follow the incident kerma
    imp = p_kerma * np.exp(-tau)
    q = 0.9 * imp / imp.sum() + 0.1 * p_kerma if imp.sum() > 0 else p_kerma
    planes, edges = _planes(thick_cm, mus, q)
    bounds = np.unique(np.concatenate([edges, planes]))
    seg_lo, seg_hi = bounds[:-1], bounds[1:]
    seg_mat = np.array([mats[min(np.searchsorted(edges, 0.5 * (a + b)) - 1, len(mats) - 1)]
                        for a, b in zip(seg_lo, seg_hi)], np.int64)
    seg_imp = np.array([2.0 ** np.searchsorted(planes, 0.5 * (a + b)) for a, b in zip(seg_lo, seg_hi)])
    cdf = np.cumsum(q) / q.sum()
    cdf[-1] = 1.0
    src_w = p_kerma / (q / q.sum()) / kf
    per = max(1, n // n_batches)
    fl_edge, fl_yield, fl_e, fl_cdf = t["fl"]
    res, lost = _slab(seg_lo, seg_hi, seg_mat, seg_imp, t["l_inc"], t["l_coh"], t["l_pe"], t["edges"], t["l_kf"],
                      t["cdf_inc"], t["cdf_coh"], fl_edge, fl_yield, fl_e, fl_cdf, energy, cdf, src_w,
                      n_batches, per, seed, coherent)
    if lost.sum() > 0:
        raise RuntimeError(f"particle stack overflowed {int(lost.sum())} times; raise SMAX")
    return McResult(unc + float(res.mean()), float(res.std(ddof=1) / math.sqrt(n_batches)), unc, per * n_batches)


def _split_radii(material: str, energy_keV: float, depth_mfp: float) -> np.ndarray:
    """Importance spheres (mfp) wherever the expected weight crossing a sphere, B(x) e^-x, halves.

    B is the ANS-6.4.3 G-P estimate where one exists (pure exponential otherwise). It only steers
    where particles are split -- splitting is unbiased for any choice -- so using the reference
    being validated against does not bias the comparison.
    """
    from shieldlab.physics import buildup as bu

    x = np.linspace(0.0, depth_mfp, 2001)
    log_pop = -x
    medium = bu.medium_for(material)
    if medium is not None:
        try:
            log_pop = log_pop + np.array([bu.exposure_log_buildup(medium, energy_keV / 1000.0, xi)[0]
                                          if xi > 0 else 0.0 for xi in x])
        except ValueError:
            pass
    log_pop = np.minimum.accumulate(log_pop)
    levels = np.arange(1, int(-log_pop[-1] / math.log(2.0)) + 1)
    radii = np.interp(-levels * math.log(2.0), log_pop[::-1], x[::-1])
    return radii[(radii > 1e-6) & (radii < depth_mfp)]


def point_buildup(material: str, energy_keV: float, mfp: Sequence[float], *, n: int = 100_000, seed: int = 1,
                  n_batches: int = 64, coherent: bool = False, fluorescence: bool = True) -> list[McResult]:
    """Air-kerma (exposure) build-up factor of a point isotropic source in an infinite medium,
    at depths `mfp` in mean free paths of `energy_keV` (coherent excluded by default, as ANS-6.4.3)."""
    e0 = np.array([float(energy_keV)])
    _check_energies(e0)
    rho = app_density(material)
    t = _tables({material: rho}, fluorescence)
    mu0 = float(_mu(t, 0, e0, coherent)[0])
    r_det = np.array([float(x) / mu0 for x in mfp])
    r_split = _split_radii(material, float(energy_keV), float(max(mfp))) / mu0
    r_kill = r_det.max() + 3.0 / mu0          # returns from beyond carry <~e^-6 of a deep tally
    per = max(1, n // n_batches)
    fl_edge, fl_yield, fl_e, fl_cdf = t["fl"]
    res, lost = _point(t["l_inc"], t["l_coh"], t["l_pe"], t["edges"], t["l_kf"], t["cdf_inc"], t["cdf_coh"],
                       fl_edge, fl_yield, fl_e, fl_cdf, float(energy_keV), r_split, r_det, r_kill,
                       n_batches, per, seed, coherent)
    if lost.sum() > 0:
        raise RuntimeError(f"particle stack overflowed {int(lost.sum())} times; raise SMAX")
    kf0 = float(_kf(t, e0)[0])
    out = []
    for j, r in enumerate(r_det):
        unc = kf0 * math.exp(-mu0 * r) / (4.0 * math.pi * r * r)
        out.append(McResult(1.0 + float(res[:, j].mean()) / unc,
                            float(res[:, j].std(ddof=1) / math.sqrt(n_batches)) / unc, 1.0, per * n_batches))
    return out
