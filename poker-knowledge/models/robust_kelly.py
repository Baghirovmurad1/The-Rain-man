#!/usr/bin/env python3
"""Risk-constrained Kelly for arbitrary discrete payouts (Stage 04 tranche 5).

Generalises the binary-bet RCK already in
Desktop_organized_supplement/03_code/kelly_supplement.py (rck(): Busseti,
Ryu & Boyd) to any discrete return distribution X (per-unit-stake profit):

    maximise_f  E[log(1 + f X)]   s.t.   E[(1 + f X)^(-lambda)] <= 1,
    lambda = ln(beta) / ln(alpha),

which by the BRB bound implies P(inf_t W_t < alpha * W_0) <= beta.
In a one-parameter family the constrained optimum sits at the moment
boundary (when binding): it is therefore >= any fractional-Kelly rule
that is feasible under the same (alpha, beta) guarantee, by construction.
The empirical content of this tranche is (a) the generalised solver,
(b) paired simulation (common random numbers) of growth and realised
ruin frequency at horizon, and (c) the misestimation behaviour: RCK
computed at an over-estimated edge (p_hat=0.55, true p=0.51) need not
keep the guarantee, while RCK at the Clopper-Pearson lower estimate
p_low95=0.50766 (220 wins in 400, the existing exp3 scenario) tracks it.

Scenarios:
  binary: X in {+1,-1}, true p=0.51 (exp1/exp3 canon of kelly_supplement);
  multi:  X in {-2,-1,0,+1,+1.5} with probs [0.02,0.44,0.08,0.415,0.045]
          (EV=+0.0025) - a blackjack-flavoured payout shape, NOT fitted
          to a specific shoe; used only to exercise the general solver.

Usage: python robust_kelly.py OUT.json [--paths 60000] [--seed 20261223]
"""
import argparse
import json
import math

import numpy as np
from scipy import stats


def growth(f, outcomes, probs):
    x = np.asarray(outcomes, float)
    if f > 0 and np.any(1 + f * x <= 0):
        return -math.inf
    return float(np.sum(probs * np.log1p(f * x)))


def moment(f, outcomes, probs, lam):
    x = np.asarray(outcomes, float)
    return float(np.sum(probs * (1 + f * x) ** (-lam)))


def kelly_fraction(outcomes, probs):
    """Maximise concave growth on [0, f_max) by ternary search (deterministic)."""
    x = np.asarray(outcomes, float)
    if float(np.sum(probs * x)) <= 0:
        return 0.0
    neg = x[x < 0]
    f_hi = 0.999999 / abs(neg.min()) if len(neg) else 1.0
    lo, hi = 0.0, f_hi
    for _ in range(200):
        m1 = lo + (hi - lo) / 3
        m2 = hi - (hi - lo) / 3
        if growth(m1, outcomes, probs) < growth(m2, outcomes, probs):
            lo = m1
        else:
            hi = m2
    return (lo + hi) / 2


def risk_constrained_fraction(outcomes, probs, alpha, beta):
    """BRB radius: Kelly fraction unless the moment constraint binds."""
    probs = np.asarray(probs, float)
    lam = math.log(beta) / math.log(alpha)
    fk = kelly_fraction(outcomes, probs)
    if fk == 0 or moment(fk, outcomes, probs, lam) <= 1.0:
        return fk, lam, False
    # first upward crossing of moment=1 on (0, fk): scan then bisect
    grid = np.linspace(0, fk, 2001)[1:]
    vals = [moment(f, outcomes, probs, lam) for f in grid]
    for i in range(1, len(grid)):
        if vals[i - 1] <= 1.0 < vals[i]:
            lo, hi = grid[i - 1], grid[i]
            for _ in range(100):
                mid = (lo + hi) / 2
                if moment(mid, outcomes, probs, lam) <= 1.0:
                    lo = mid
                else:
                    hi = mid
            return (lo + hi) / 2, lam, True
    return fk, lam, False  # numerical fallback: constraint never crossed upward


def theta_bound(f, outcomes, probs, alpha):
    """Infinite-horizon ruin bound alpha^theta, theta>0 root of E[(1+fX)^-theta]=1.

    This is the sharpest BRB-type bound (lambda=theta gives the tightest
    certificate).  At the Kelly fraction theta=1 (first-order condition);
    for growth<0 rules no positive root exists and the bound is 1.
    """
    x = np.asarray(outcomes, float); probs = np.asarray(probs, float)
    if f <= 0 or growth(f, outcomes, probs) <= 0:
        return dict(theta=None, bound=1.0)
    def m(th):
        return float(np.sum(probs * (1 + f * x) ** (-th))) - 1.0
    prev_t, prev_m = 0.01, m(0.01)
    th = 0.02
    while th <= 60.0:
        cur = m(th)
        if prev_m < 0 <= cur:
            lo, hi = prev_t, th
            for _ in range(80):
                mid = (lo + hi) / 2
                if m(mid) < 0:
                    lo = mid
                else:
                    hi = mid
            root = (lo + hi) / 2
            return dict(theta=float(root), bound=float(alpha ** root))
        prev_t, prev_m = th, cur
        th += 0.01
    return dict(theta=None, bound=1.0)


def simulate(fractions, outcomes, probs, alpha, horizon, paths, seed, chunk=5000):
    """Paired paths (common random numbers across rules), chunked by paths."""
    rng = np.random.default_rng(seed)
    outcomes = np.asarray(outcomes, float)
    probs = np.asarray(probs, float)
    acc = {name: [] for name in fractions}
    done = 0
    while done < paths:
        n = min(chunk, paths - done)
        idx = rng.choice(len(outcomes), size=(n, horizon), p=probs)
        x = outcomes[idx]
        for name, f in fractions.items():
            if f <= 0:
                logw = np.zeros((n, horizon))
            else:
                logw = np.cumsum(np.log1p(f * x), axis=1)
            ruin = (logw.min(axis=1) < math.log(alpha)).astype(float)
            acc[name].append(np.c_[logw[:, -1] / horizon, ruin])
        done += n
    out = {}
    for name, rows in acc.items():
        a = np.concatenate(rows)
        g, ruin = a[:, 0], a[:, 1]
        p_ruin = float(ruin.mean())
        se = float(math.sqrt(max(p_ruin * (1 - p_ruin), 1e-16) / paths))
        out[name] = dict(f=float(fractions[name]), growth_mean=float(g.mean()),
                         growth_se=float(g.std(ddof=1) / math.sqrt(paths)),
                         p_ruin=float(p_ruin), se_p_ruin=se,
                         p_ruin_upper_3se=float(p_ruin + 3 * se))
    return out


def scenario_binary(paths, seed):
    alpha, beta = 0.5, 0.1
    out_x, true_p = [1.0, -1.0], 0.51
    p_hat, p_low = 0.55, 0.50766  # 0.55 misestimate; CP95 lower for 220/400 is 0.50766
    probs_true = np.array([true_p, 1 - true_p])
    def rck(p):
        f, lam, _ = risk_constrained_fraction(out_x, [p, 1 - p], alpha, beta)
        return f, lam
    fractions = {}
    fractions["full_est_p55"] = kelly_fraction(out_x, [p_hat, 1 - p_hat])
    fractions["half_est_p55"] = 0.5 * fractions["full_est_p55"]
    fractions["rck_est_p55"], lam = rck(p_hat)
    fractions["rck_low_p50766"], _ = rck(p_low)
    fractions["full_true_p51"] = kelly_fraction(out_x, probs_true)
    fractions["rck_true_p51"], _ = rck(true_p)
    fractions["half_true_p51"] = 0.5 * fractions["full_true_p51"]
    sim = simulate(fractions, out_x, probs_true, alpha, horizon=1000, paths=paths, seed=seed)
    theta_bounds = {name: theta_bound(f, out_x, probs_true, alpha) for name, f in fractions.items()}
    # largest moment-feasible standard fractional rule at the true distribution
    feas = [k * fractions["full_true_p51"] for k in (0.05, 0.1, 0.2, 0.25, 1/3, 0.4, 0.45, 0.5)
            if moment(k * fractions["full_true_p51"], out_x, probs_true, lam) <= 1.0]
    feas_growth = max((growth(f, out_x, probs_true) for f in feas), default=0.0)
    return dict(alpha=alpha, beta=beta, lam=lam, horizon=1000, paths=paths,
                theta_bounds_infinite_horizon=theta_bounds,
                fractions=fractions, simulation=sim,
                checks=dict(
                    rck_true_ruin_within_beta_3se=bool(sim["rck_true_p51"]["p_ruin_upper_3se"] <= beta + 1e-15),
                    rck_true_growth_ge_half_true=bool(sim["rck_true_p51"]["growth_mean"] >= sim["half_true_p51"]["growth_mean"]),
                    rck_low_ruin_within_beta_3se=bool(sim["rck_low_p50766"]["p_ruin_upper_3se"] <= beta + 1e-15),
                    full_est_ruin_violates_beta=bool(sim["full_est_p55"]["p_ruin"] > beta),
                    # oracle half-Kelly is NOT moment-feasible at (alpha,beta): its
                    # infinite-horizon theta bound exceeds beta although the finite
                    # horizon (1000) simulation shows few hits yet
                    half_true_moment_infeasible=bool(moment(fractions["half_true_p51"], out_x, probs_true, lam) > 1.0),
                    half_true_theta_bound_gt_beta=bool(theta_bounds["half_true_p51"]["bound"] > beta),
                    rck_true_theta_bound_le_beta_tol=bool(theta_bounds["rck_true_p51"]["bound"] <= beta * 1.01),
                    rck_true_growth_ge_max_feasible_fractional=bool(
                        growth(fractions["rck_true_p51"], out_x, probs_true) >= feas_growth - 1e-15),
                    max_feasible_fractional_growth=float(feas_growth)))


def scenario_multi(paths, seed):
    alpha, beta = 0.5, 0.1
    outcomes = [-2.0, -1.0, 0.0, 1.0, 1.5]
    probs = np.array([0.02, 0.44, 0.08, 0.415, 0.045])
    fk = kelly_fraction(outcomes, probs)
    fr, lam, binding = risk_constrained_fraction(outcomes, probs, alpha, beta)
    fractions = dict(full=fk, half=0.5 * fk, rck=fr)
    sim = simulate(fractions, outcomes, probs, alpha, horizon=2000, paths=paths, seed=seed)
    return dict(outcomes=outcomes, probs=probs.tolist(), ev=float(np.sum(probs * np.array(outcomes))),
                alpha=alpha, beta=beta, lam=lam, binding=binding, horizon=2000, paths=paths,
                fractions=fractions, simulation=sim,
                moment_at_kelly=moment(fk, outcomes, probs, lam),
                moment_at_rck=moment(fr, outcomes, probs, lam))


def run(paths=60000, seed=20261223):
    return dict(seed=seed,
                binary=scenario_binary(paths, seed),
                multi=scenario_multi(min(paths, 40000), seed + 1),
                note=("RCK guarantee is at the distribution it is computed from; "
                      "misestimated edge (rck_est_p55 at true p=0.51) is reported, not hidden."))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--paths", type=int, default=60000)
    ap.add_argument("--seed", type=int, default=20261223)
    a = ap.parse_args()
    res = run(a.paths, a.seed)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    for name, s in res["binary"]["simulation"].items():
        print(f"binary {name}: f={s['f']:.5f} growth={s['growth_mean']:.6f} p_ruin={s['p_ruin']:.4f}")
    print("binary checks:", res["binary"]["checks"])
    m = res["multi"]
    for name, s in m["simulation"].items():
        print(f"multi {name}: f={s['f']:.6f} growth={s['growth_mean']:.7f} p_ruin={s['p_ruin']:.4f}")


if __name__ == "__main__":
    main()
