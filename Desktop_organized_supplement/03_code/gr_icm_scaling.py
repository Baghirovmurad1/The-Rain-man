#!/usr/bin/env python3
"""Stage 04.2 Block 4: GR-ICM numerics beyond the direct solve.

- Iterative solvers (GMRES / BiCGSTAB) on the same sparse system as
  icm_exact.gr_icm, compared by residual, correction size and time.
- Permutation invariance: relabelling players must relabel equities.
- Boundary behaviour: zero stacks, single player, payouts shorter than field.
- Unit scaling: for fixed proportions, GR equities as the chip unit is
  refined (stacks N*s).  ICM is scale-invariant; GR is not.  Fit
  value(N) = value_inf + C * N^-p and Richardson-extrapolate.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import icm_exact as icm


def gr_icm_iterative(stacks_units, payouts, method="gmres", tol=1e-12):
    """Iterative solve of the GR linear system.  Returns (values, info)."""
    from scipy.sparse.linalg import bicgstab, gmres

    A, B, states = icm._gr_system(stacks_units, payouts)
    start = tuple(sorted(enumerate(int(s) for s in stacks_units)))
    si = states.index(start)
    solver = gmres if method == "gmres" else bicgstab
    x = np.zeros_like(B)
    total_iters = 0
    converged = True
    t0 = time.perf_counter()
    for j in range(B.shape[1]):
        counter = {"n": 0}

        def cb(xk, counter=counter):
            counter["n"] += 1

        kwargs = dict(rtol=tol, atol=0.0, callback=cb)
        if method == "gmres":
            kwargs["callback_type"] = "pr_norm"
        xj, info_code = solver(A, B[:, j], **kwargs)
        total_iters += counter["n"]
        converged = converged and (info_code == 0)
        x[:, j] = xj
    dt = time.perf_counter() - t0
    resid = float(np.max(np.abs(B - A @ x)))
    direct = icm.gr_icm(stacks_units, payouts)
    vals = [float(x[si, i]) for i in range(len(stacks_units))]
    return vals, dict(method=method, tol=tol, converged=converged, iterations=total_iters,
                      max_residual=resid, time_s=dt,
                      max_abs_vs_direct=max(abs(a - b) for a, b in zip(vals, direct)),
                      n_states=len(states))


def permutation_invariance(stacks, payouts, perm):
    """perm: new order of players.  Returns max deviation from exact relabelling."""
    base = icm.gr_icm(stacks, payouts)
    permuted_stacks = [stacks[i] for i in perm]
    vals = icm.gr_icm(permuted_stacks, payouts)
    expected = [base[i] for i in perm]
    return max(abs(a - b) for a, b in zip(vals, expected))


def boundary_cases():
    out = {}
    # single player
    out["single_player_gr(5,[70,30,0])"] = icm.gr_icm([5], [70, 30, 0])
    out["single_player_icm"] = icm.exact_icm([5], [70, 30, 0])
    # zero stack in ICM: gets last place payout with probability 1
    out["icm_zero_stack(10,0)"] = icm.exact_icm([10, 0], [70, 30])
    out["icm_zero_stack(10,10,0)"] = icm.exact_icm([10, 10, 0], [70, 30, 0])
    # payouts shorter than field: GR/ICM players beyond paid places get 0
    out["gr_short_payouts(3,2,1,[10])"] = icm.gr_icm([3, 2, 1], [10])
    out["icm_short_payouts(3,2,1,[10])"] = icm.exact_icm([3, 2, 1], [10])
    # GR with a zero stack is not defined by the transition rules
    # (a player on 0 cannot lose a chip); icm_exact must reject it.
    try:
        icm.gr_icm([3, 0], [10, 0])
        out["gr_zero_stack"] = "no error (unexpected)"
    except Exception as e:  # noqa: BLE001 - recorded for the audit
        out["gr_zero_stack"] = f"raised {type(e).__name__}: {e}"
    return out


def scaling_study(proportions, payouts, Ns):
    rows = []
    for N in Ns:
        stacks = [N * s for s in proportions]
        t0 = time.perf_counter()
        vals = icm.gr_icm(stacks, payouts)
        dt = time.perf_counter() - t0
        rep = icm.gr_icm_error_report(stacks, payouts)
        rows.append(dict(N=N, stacks=stacks, gr=vals, time_s=dt,
                         n_states=rep["n_states"],
                         residual_after=rep["max_abs_residual_after"]))
        print(f"N={N}: GR={[round(v, 4) for v in vals]} states={rep['n_states']} {dt:.1f}s", flush=True)
    return rows


def richardson_fit(rows):
    """Fit v(N) = v_inf + C*N^-p per player (least squares on log scale with
    v_inf from the largest-N value as starting point; then linear fit)."""
    Ns = np.array([r["N"] for r in rows], dtype=float)
    fits = []
    n_players = len(rows[0]["gr"])
    for i in range(n_players):
        v = np.array([r["gr"][i] for r in rows])
        # grid search p, linear v_inf + C*N^-p by least squares
        best = None
        for p in np.linspace(0.1, 3.0, 291):
            X = np.column_stack([np.ones_like(Ns), Ns ** (-p)])
            coef, *_ = np.linalg.lstsq(X, v, rcond=None)
            err = float(np.max(np.abs(X @ coef - v)))
            if best is None or err < best[0]:
                best = (err, float(p), float(coef[0]), float(coef[1]))
        err, p, v_inf, C = best
        fits.append(dict(player=i, v_inf=v_inf, C=C, p=p, max_abs_fit_err=err,
                         extrapolated_limit=v_inf))
    return fits


def experiment():
    out = {}
    # iterative vs direct
    it_rows = []
    for stacks, payouts in [([5, 3, 2], [70, 30, 0]), ([4, 3, 2, 1], [50, 30, 20, 0])]:
        for method in ("gmres", "bicgstab"):
            vals, info = gr_icm_iterative(stacks, payouts, method)
            info["stacks"] = stacks
            it_rows.append(info)
            print(info, flush=True)
    out["iterative_vs_direct"] = it_rows
    # permutation invariance
    perms = []
    for perm in ([2, 0, 1], [1, 2, 0], [2, 1, 0]):
        d = permutation_invariance([5, 3, 2], [70, 30, 0], perm)
        perms.append(dict(perm=perm, max_deviation=d))
        print("perm", perm, "max_dev", d, flush=True)
    out["permutation_invariance"] = perms
    out["boundary"] = boundary_cases()
    print(out["boundary"], flush=True)
    # scaling
    rows = scaling_study([5, 3, 2], [70, 30, 0], Ns=[1, 2, 5, 10, 20])
    out["scaling_5_3_2"] = rows
    out["richardson_5_3_2"] = richardson_fit(rows)
    out["icm_scale_invariant"] = icm.exact_icm([5, 3, 2], [70, 30, 0])
    print("richardson:", out["richardson_5_3_2"], flush=True)
    return out


if __name__ == "__main__":
    import json
    res = experiment()
    json.dump(res, open(sys.argv[1], "w"), indent=1) if len(sys.argv) > 1 else None
