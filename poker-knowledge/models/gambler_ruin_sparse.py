#!/usr/bin/env python3
"""Sparse exact solver for the 3-player gambler's-ruin chain + ICM regression
adjustment (Stage 04, first tranche, task 2; PS21).

The dense solver in poker-knowledge/gambler_ruin_icm_check.py builds an
(n x n) dense system, n ~ N^2/2, which limits it to N<=30 in practice.
Here the same absorbing-chain equations are assembled as a sparse system
(6 neighbours per state) and solved directly with scipy.sparse.linalg.
One solve at total capital N yields elimination-order probabilities for
EVERY starting capital triple with sum N, which gives the training grid
for the regression adjustment of Diaconis & Ethier, "Gambler's Ruin and
the ICM", sec.3: the ratio P^GR/P^ICM is a smooth function of the
normalised capitals, fitted here by a degree-6 polynomial in shares
(x=A/N, y=B/N) of log-ratio, per elimination order.

Also tested: the scaling conjecture of sec.4,
P_{nA,nB,nC}(order) ~= P_{A,B,C}(order), and the (1,1,N-2) decay
p ~ const/N^3 at larger N (paper sec.2.5; dense check reached N=30).

Usage: python gambler_ruin_sparse.py OUT.json [--train-N 60] [--eval-N 90]
"""
import argparse
import itertools
import json
import time

import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spla

ORDERS = list(itertools.permutations([0, 1, 2]))
PAIRS = [(0, 1), (0, 2), (1, 2)]


def build_system(N):
    """Sparse (I-Q) and RHS (order probabilities from boundary hits) for total N."""
    states = [(a, b, N - a - b) for a in range(1, N) for b in range(1, N - a)
              if N - a - b >= 1]
    idx = {s: i for i, s in enumerate(states)}
    rows, cols, data = [], [], []
    R = np.zeros((len(states), 6))
    for s, i in idx.items():
        rows.append(i); cols.append(i); data.append(1.0)
        for (x, y) in PAIRS:
            for winner, loser in ((x, y), (y, x)):
                p = 1.0 / 6.0
                nxt = list(s)
                nxt[winner] += 1
                nxt[loser] -= 1
                if nxt[loser] == 0:
                    first = loser
                    rest = [q for q in (0, 1, 2) if q != first]
                    u, v = rest
                    for second, prob2 in ((u, nxt[v] / N), (v, nxt[u] / N)):
                        third = [q for q in (0, 1, 2) if q not in (first, second)][0]
                        R[i, ORDERS.index((first, second, third))] += p * prob2
                else:
                    rows.append(i); cols.append(idx[tuple(nxt)]); data.append(-p)
    A = sp.csc_matrix((data, (rows, cols)), shape=(len(states), len(states)))
    return states, idx, A, R


def solve_all_starts(N):
    """Return (states, orders_probs[n,6]) exact GR order probs for all starts."""
    states, idx, A, R = build_system(N)
    sol = spla.spsolve(A, R)
    return states, np.asarray(sol)


def orders_at(sol_by_N, caps):
    states, sol = sol_by_N[sum(caps)]
    i = states.index(tuple(caps))
    return {ORDERS[j]: float(sol[i, j]) for j in range(6)}


def icm_orders(caps):
    N = sum(caps)
    return {o: (caps[o[2]] / N) * (caps[o[1]] / (N - caps[o[2]])) for o in ORDERS}


def poly_features(x, y, deg=6):
    cols = []
    for i in range(deg + 1):
        for j in range(deg + 1 - i):
            cols.append((x ** i) * (y ** j))
    return np.array(cols)


def fit_regression(states, sol, N, holdout=lambda a, b: (a * 7 + b * 13) % 5 == 0, deg=6):
    """Fit log(Pgr/Picm) ~ poly6(shares) per order on non-holdout triples."""
    X, Y, keep = [], [], []
    for row_i, (a, b, c) in enumerate(states):
        if holdout(a, b):
            continue
        icm = icm_orders((a, b, c))
        X.append(poly_features(a / N, b / N, deg))
        Y.append([np.log(sol[row_i, j] / icm[ORDERS[j]]) for j in range(6)])
        keep.append((a, b, c))
    X = np.array(X).T  # (terms, points)
    Y = np.array(Y).T  # (6, points)
    coef, *_ = np.linalg.lstsq(X.T, Y.T, rcond=None)
    return coef.T  # (6, terms)


def predict_adjusted(coef, caps, deg=6):
    N = sum(caps)
    x = poly_features(caps[0] / N, caps[1] / N, deg)
    icm = icm_orders(caps)
    raw = np.array([icm[o] * np.exp(float(coef[j] @ x)) for j, o in enumerate(ORDERS)])
    raw = raw / raw.sum()
    return {ORDERS[j]: float(raw[j]) for j in range(6)}


def eval_set(states, sol, selector, coef=None, deg=6):
    """max/rmse |GR-ICM| and |GR-adjusted| over selected starting triples."""
    errs_raw, errs_adj = [], []
    for row_i, caps in enumerate(states):
        if not selector(*caps):
            continue
        gr = {ORDERS[j]: sol[row_i, j] for j in range(6)}
        icm = icm_orders(caps)
        errs_raw += [abs(gr[o] - icm[o]) for o in ORDERS]
        if coef is not None:
            adj = predict_adjusted(coef, caps, deg)
            errs_adj += [abs(gr[o] - adj[o]) for o in ORDERS]
    out = dict(max_abs_diff_icm=float(max(errs_raw)),
               rmse_icm=float(np.sqrt(np.mean(np.square(errs_raw)))),
               points=len(errs_raw) // 6)
    if coef is not None:
        out.update(max_abs_diff_adjusted=float(max(errs_adj)),
                   rmse_adjusted=float(np.sqrt(np.mean(np.square(errs_adj)))))
    return out


def run(train_N=60, eval_N=90, decay_Ns=(30, 60, 120, 200)):
    result = dict(checks={}, decay=[], scaling=[], timings={})
    sols = {}

    def get(N):
        if N not in sols:
            t0 = time.time()
            sols[N] = solve_all_starts(N)
            result["timings"][str(N)] = dict(states=len(sols[N][0]), seconds=round(time.time() - t0, 3))
        return sols[N]

    # decay (1,1,N-2): p(first out = player3) * N^3 stability, sparse at large N
    for N in decay_Ns:
        states, sol = get(N)
        gr = orders_at(sols, (1, 1, N - 2))
        p3 = gr[(2, 0, 1)] + gr[(2, 1, 0)]
        result["decay"].append(dict(N=N, p_gr_first_out_player3=p3, gr_times_N3=p3 * N ** 3,
                                    p_icm_first_out_player3=2.0 / (N * (N - 1))))

    # regression adjustment: fit on train_N grid minus holdout, eval on holdout + eval_N
    states_tr, sol_tr = get(train_N)
    coef = fit_regression(states_tr, sol_tr, train_N)
    result["regression"] = dict(
        train_N=train_N, eval_N=eval_N, degree=6,
        holdout=eval_set(states_tr, sol_tr, lambda a, b, c: (a * 7 + b * 13) % 5 == 0, coef),
        external=eval_set(*get(eval_N), lambda a, b, c: True, coef))

    # scaling conjecture sec.4: P_{nA,nB,nC} vs P_{A,B,C}
    for base in ((1, 1, 1), (1, 2, 3), (2, 3, 5)):
        ref = orders_at(sols, base) if sum(base) in sols else None
        if ref is None:
            get(sum(base))
            ref = orders_at(sols, base)
        for n in (2, 3, 5, 8):
            caps = tuple(n * v for v in base)
            if sum(caps) > 200:
                continue
            get(sum(caps))
            got = orders_at(sols, caps)
            result["scaling"].append(dict(
                base=list(base), scale=n, capitals=list(caps),
                max_abs_diff_vs_base=float(max(abs(got[o] - ref[o]) for o in ORDERS))))
    result["conclusion"] = (
        "Sparse exact GR order probabilities; ICM regression adjustment (poly6 in shares) "
        "and scaling-conjecture errors are reported per set in regression/scaling. "
        "Decay p(1,1,N-2 first out)*N^3 should stabilise (paper sec.2.5, const/N^3) "
        "while ICM 2/(N(N-1)) gives ~2N.")
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--train-N", type=int, default=60)
    ap.add_argument("--eval-N", type=int, default=90)
    a = ap.parse_args()
    res = run(a.train_N, a.eval_N)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    print(json.dumps(res["timings"], indent=1))
    print(json.dumps(res["regression"], indent=1))
    for d in res["decay"]:
        print(d["N"], f"GR*N^3={d['gr_times_N3']:.3f}")


if __name__ == "__main__":
    main()
