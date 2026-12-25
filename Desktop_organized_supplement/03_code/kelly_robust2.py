#!/usr/bin/env python3
"""Stage 04.2 Block 6: robust Kelly extensions.

Building on kelly_dependent (Gaussian-copula blocks, Markov sequences):

1. CVaR-constrained Kelly on the two-bet block: maximise worst-case growth
   subject to CVaR_{0.95}(-log(1+fS)) <= c over a (p, rho) rectangle.
2. KL-DRO Kelly: ambiguity set {q : KL(q || q_emp) <= eps} over the three
   block outcomes {+2, 0, -2}; worst case by exponential tilting.
3. Regime-switching win probability p_t in {0.49, 0.55} (two-state Markov
   chain): growth/drawdown of candidate fractions per regime and overall.
4. Circular block bootstrap of a positively autocorrelated outcome series:
   drawdown estimates vs block length (iid bootstrap as block length 1).

All fractions are per-bet stakes on a +/-1 outcome (block model: f per bet,
exposure 2f).  Observed sample as before: 220 wins / 400 (p_hat = 0.55).
"""
from __future__ import annotations

import math

import numpy as np
from scipy import optimize, stats

import kelly_dependent as kd


# --------------------------------------------------------------------------- #
# 1. CVaR-constrained Kelly (block of 2, Gaussian copula)
# --------------------------------------------------------------------------- #
def block_atoms(f, p, rho):
    """(loss, prob) atoms for L = -log(1+fS), S in {+2,0,-2}."""
    qa, qb, qc = kd.joint2(p, rho)
    if 2 * f >= 1:
        return None
    return [(-math.log1p(2 * f), qa), (0.0, qb), (-math.log1p(-2 * f), qc)]


def cvar_loss(f, p, rho, level=0.95):
    atoms = block_atoms(f, p, rho)
    if atoms is None:
        return np.inf
    atoms = sorted(atoms, key=lambda t: -t[0])  # worst loss first
    tail = 1.0 - level
    acc, mass = 0.0, 0.0
    for loss, prob in atoms:
        take = min(prob, tail - mass)
        if take <= 0:
            break
        acc += take * loss
        mass += take
    return acc / tail if tail > 0 else atoms[0][0]


def cvar_constrained(p_lo=0.5077, p_hi=0.57, rho_max=0.5, cvar_cap=0.15, level=0.95):
    p_grid = np.linspace(p_lo, p_hi, 9)
    rho_grid = np.linspace(0.0, rho_max, 6)

    def worst_growth(f):
        return min(kd.growth_block2(f, p, r) for p in p_grid for r in rho_grid)

    def worst_cvar(f):
        return max(cvar_loss(f, p, r, level) for p in p_grid for r in rho_grid)

    grid = np.linspace(0.0, 0.45, 361)
    feas = [f for f in grid if worst_cvar(f) <= cvar_cap]
    if not feas:
        return dict(f=0.0, cvar_cap=cvar_cap, note="infeasible grid")
    vals = [(worst_growth(f), f) for f in feas]
    gbest, fbest = max(vals)
    return dict(f=float(fbest), worst_growth=float(gbest),
                worst_cvar=float(worst_cvar(fbest)), cvar_cap=cvar_cap, level=level)


# --------------------------------------------------------------------------- #
# 2. KL-DRO Kelly over block outcomes
# --------------------------------------------------------------------------- #
def _kl_worst_case(gains, q_emp, eps):
    """min_q E_q[g] s.t. KL(q||q_emp) <= eps.  Tilting q_i ~ q_emp exp(-t g_i)."""
    gains = np.asarray(gains, dtype=float)
    q_emp = np.asarray(q_emp, dtype=float)
    gmin = float(np.min(gains @ q_emp))  # not used directly
    # unconstrained worst (boundary of simplex against eps) solved via t
    def tilted(t):
        w = q_emp * np.exp(-t * (gains - gains.min()))
        w = w / w.sum()
        kl = float(np.sum(w * np.log(w / q_emp)))
        return w, kl

    # if even the worst vertex is within eps, t -> inf; cap search
    lo, hi = 0.0, 1.0
    w_hi, kl_hi = tilted(hi)
    while kl_hi < eps and hi < 1e6:
        hi *= 2
        w_hi, kl_hi = tilted(hi)
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        _, kl_mid = tilted(mid)
        if kl_mid < eps:
            lo = mid
        else:
            hi = mid
    w, _ = tilted(hi if kl_hi >= eps else lo)
    # if eps is huge the infimum is min gain; tilting approaches it
    return float(w @ gains)


def kl_dro_fraction(p_hat=0.55, rho_emp=0.25, eps=0.05):
    q_emp = np.array(kd.joint2(p_hat, rho_emp))  # P(S=+2), P(S=0), P(S=-2)

    def worst(f):
        if 2 * f >= 1:
            return -np.inf
        gains = [math.log1p(2 * f), 0.0, math.log1p(-2 * f)]
        return _kl_worst_case(gains, q_emp, eps)

    grid = np.linspace(0.0, 0.45, 181)
    vals = [worst(f) for f in grid]
    i = int(np.argmax(vals))
    return dict(f=float(grid[i]), worst_growth=float(vals[i]), eps=eps,
                q_emp=[float(x) for x in q_emp])


# --------------------------------------------------------------------------- #
# 3. Regime-switching p_t
# --------------------------------------------------------------------------- #
def regime_paths(rng, n_paths, horizon, p_states=(0.49, 0.55), trans=((0.98, 0.02), (0.05, 0.95))):
    """Two-state Markov chain for p_t; wins Bernoulli(p_t)."""
    U = rng.random((n_paths, horizon))
    V = rng.random((n_paths, horizon))
    state = (rng.random(n_paths) < 0.5).astype(int)  # start state index
    wins = np.empty((n_paths, horizon), dtype=bool)
    regime_of_step = np.zeros((n_paths, horizon), dtype=int)
    for t in range(horizon):
        regime_of_step[:, t] = state
        p_t = np.where(state == 0, p_states[0], p_states[1])
        wins[:, t] = V[:, t] < p_t
        stay = np.where(state == 0, trans[0][0], trans[1][1])
        switch = rng.random(n_paths) >= stay
        state = np.where(switch, 1 - state, state)
    return wins, regime_of_step


# --------------------------------------------------------------------------- #
# 4. Circular block bootstrap
# --------------------------------------------------------------------------- #
def block_bootstrap_series(series, horizon, block_len, rng):
    n = len(series)
    reps = []
    need = horizon
    out = np.empty(horizon, dtype=bool)
    filled = 0
    while filled < need:
        start = int(rng.integers(0, n))
        idx = (start + np.arange(block_len)) % n
        take = min(block_len, need - filled)
        out[filled:filled + take] = series[idx[:take]]
        filled += take
    return out


def bootstrap_drawdown(base_series, fractions, horizon=500, reps=4000,
                       block_lens=(1, 5, 20, 100), seed=20261224):
    rng = np.random.default_rng(seed)
    out = {}
    H = horizon
    for bl in block_lens:
        acc = {nm: [] for nm in fractions}
        for _ in range(reps):
            s = block_bootstrap_series(base_series, H, bl, rng)
            for nm, f in fractions.items():
                if f <= 0:
                    acc[nm].append(0.0)
                    continue
                inc = np.where(s, math.log1p(f), math.log1p(-f))
                W = np.cumsum(inc)
                acc[nm].append(1.0 if W.min() < math.log(0.5) - 1e-12 else 0.0)
        out[f"block={bl}"] = {nm: float(np.mean(v)) for nm, v in acc.items()}
    return out


# --------------------------------------------------------------------------- #
def experiment(seed=20261224):
    rng = np.random.default_rng(seed)
    p_hat = 0.55
    p_lo = float(stats.beta.ppf(0.05, 220, 400 - 220 + 1))
    rob = kd.robust_fraction_gauss(p_lo, 0.57, 0.5)
    f_plugin = kd.plugin_fraction_block2(p_hat, 0.0)
    cvar = cvar_constrained(cvar_cap=0.15)
    cvar_tight = cvar_constrained(cvar_cap=0.02)
    dro = {f"eps={e}": kl_dro_fraction(eps=e) for e in (0.001, 0.003, 0.01, 0.05)}
    fractions = {
        "plug-in": f_plugin,
        "robust_rect": rob["f"],
        "cvar_cap0.15": cvar["f"],
        "kl_dro_eps0.003": dro["eps=0.003"]["f"],
        "half_plugin": 0.5 * f_plugin,
    }
    # regime switching evaluation (per-bet fractions, single-bet outcomes)
    wins, regimes = regime_paths(rng, 20000, 500)
    sim = kd.simulate_rules(wins, fractions)
    # per-regime growth: restrict to steps in each regime (approx via masks)
    per_regime = {}
    for reg, nm in ((0, "p=0.49"), (1, "p=0.55")):
        mask = regimes == reg
        per_regime[nm] = {}
        for fname, f in fractions.items():
            if f <= 0:
                per_regime[nm][fname] = 0.0
                continue
            inc = np.where(wins, math.log1p(f), math.log1p(-f))
            per_regime[nm][fname] = float(inc[mask].mean())
    # block bootstrap on autocorrelated series (rho=0.6, p=0.51)
    base_series = kd.markov_wins(rng, 1, 20000, 0.51, 0.6)[0]
    boot = bootstrap_drawdown(base_series, fractions, reps=3000)
    # true markov drawdown reference (same fractions, exact-ish via sim)
    true_m = kd.simulate_rules(kd.markov_wins(rng, 20000, 500, 0.51, 0.6), fractions)
    return dict(
        observed=dict(p_hat=p_hat, p_lo95=p_lo),
        fractions=fractions,
        cvar=cvar, cvar_tight=cvar_tight,
        kl_dro=dro,
        regime=dict(overall=sim, per_regime_growth=per_regime),
        bootstrap=boot,
        markov_true_drawdown={k: v["p_min_below_half"] for k, v in true_m.items()},
        seed=seed,
    )


if __name__ == "__main__":
    import json, sys
    res = experiment()
    print("fractions", {k: round(v, 5) for k, v in res["fractions"].items()})
    print("cvar", res["cvar"])
    print("dro", {k: (round(v["f"], 5), round(v["worst_growth"], 6)) for k, v in res["kl_dro"].items()})
    print("bootstrap P(min<0.5):")
    for k, v in res["bootstrap"].items():
        print(" ", k, {kk: round(vv, 4) for kk, vv in v.items()})
    print("markov true:", {k: round(v, 4) for k, v in res["markov_true_drawdown"].items()})
    if len(sys.argv) > 1:
        json.dump(res, open(sys.argv[1], "w"), indent=1)
