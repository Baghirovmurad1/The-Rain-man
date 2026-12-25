#!/usr/bin/env python3
"""AIVAT smoke experiment on Kuhn poker (Stage 04, first tranche, task 1).

Implements the trajectory correction-term core of AIVAT (Burch et al.,
AAAI 2018; in repo: poker-knowledge/sources/25_11481-13-15009-1-2-20201228.pdf)
on a fully enumerable 2-player Kuhn game with a fixed known behavioural
strategy sigma for both players:

  corrected(z) = u(z) + sum over decision points (chance deal + player
                 actions) of [ E_{a~sigma}[Qhat(s,a)] - Qhat(s,a_obs) ]

where Qhat is an arbitrary fixed value estimate.  Correction terms have
conditional expectation zero for ANY Qhat (paper, Theorem 1, p.5: the
expected sum of correction terms is 0), so the estimator is unbiased for
E[u] regardless of Qhat quality; with Qhat = true Q the sum telescopes to
the exact game value on every trajectory (zero variance).  We also compute,
as a separate benchmark (not summed with the corrections, to avoid the
double-counting the paper warns about, p.4), the imaginary-observation
base value: the exact conditional expectation of u over all deals given
the observed action sequence, weighted by sigma's reach probabilities.

Scope limit (honest): the partition-matched combined AIVAT estimator of
the paper (imaginary base + corrections over partitions H/W) is NOT
implemented here; this smoke tranche implements the correction terms and
the imaginary base separately and verifies both are unbiased, with the
correction terms reducing variance under an imprecise Qhat taken from a
different heuristic policy sigma'.

Usage: python aivat_smoke.py OUT.json [--samples 200000] [--seed 20261223]
"""
import argparse
import json
import math
from itertools import permutations

import numpy as np

RANKS = (0, 1, 2)  # J, Q, K
DEALS = list(permutations(RANKS, 2))

# sigma: P(bet/call action 'b') by (player, own card, history)
SIGMA = {
    (0, 0, ""): 0.10, (0, 1, ""): 0.40, (0, 2, ""): 0.80,
    (0, 0, "pb"): 0.10, (0, 1, "pb"): 0.50, (0, 2, "pb"): 0.90,
    (1, 0, "p"): 0.20, (1, 1, "p"): 0.50, (1, 2, "p"): 0.90,
    (1, 0, "b"): 0.15, (1, 1, "b"): 0.55, (1, 2, "b"): 0.95,
}
# heuristic policy sigma' used only to build the imprecise Qhat
SIGMA_HEUR = {
    (0, 0, ""): 0.05, (0, 1, ""): 0.30, (0, 2, ""): 0.70,
    (0, 0, "pb"): 0.05, (0, 1, "pb"): 0.35, (0, 2, "pb"): 0.80,
    (1, 0, "p"): 0.10, (1, 1, "p"): 0.40, (1, 2, "p"): 0.80,
    (1, 0, "b"): 0.05, (1, 1, "b"): 0.40, (1, 2, "b"): 0.90,
}


def node_player(history: str) -> int:
    return (0, 1, 0, 1)[len(history)] if history in ("", "p", "pb", "b") else None


NODES = [(deal, h) for deal in DEALS for h in ("", "p", "b", "pb")]


def payoff(deal, seq) -> float:
    """Player-0 net payoff for deal (c0,c1) and action sequence seq."""
    c0, c1 = deal
    win = 1.0 if c0 > c1 else -1.0
    seq = tuple(seq)
    if seq == ("b", "p"):
        return 1.0
    if seq == ("p", "b", "p"):
        return -1.0
    if seq == ("p", "p"):
        return win
    if seq in (("b", "b"), ("p", "b", "b")):
        return 2.0 * win
    raise ValueError(seq)


def q_values(table) -> dict:
    """Exact Q(node, action) under behavioural table (prob of action 'b')."""
    memo: dict = {}

    def ev(deal, seq):
        seq = tuple(seq)
        if seq in (("b", "p"), ("p", "b", "p"), ("p", "p"), ("b", "b"), ("p", "b", "b")):
            return payoff(deal, seq)
        p = node_player("".join(seq))
        card = deal[p]
        pb = table[(p, card, "".join(seq))]
        return (1 - pb) * ev(deal, seq + ("p",)) + pb * ev(deal, seq + ("b",))

    out = {}
    for deal in DEALS:
        for hist in ("", "p", "b", "pb"):
            out[(deal, hist)] = (ev(deal, tuple(hist) + ("p",)), ev(deal, tuple(hist) + ("b",)))
    return out


def first_node_value(deal, table, qhat) -> float:
    pb = table[(0, deal[0], "")]
    q = qhat[(deal, "")]
    return (1 - pb) * q[0] + pb * q[1]


def sample_trajectory(rng, table):
    deal = DEALS[int(rng.integers(6))]
    seq, nodes = [], []
    hist = ""
    while True:
        p = node_player(hist)
        pb = table[(p, deal[p], hist)]
        a = 1 if rng.random() < pb else 0
        nodes.append(((deal, hist), a))
        seq.append("b" if a else "p")
        hist = "".join(seq)
        if tuple(seq) in (("b", "p"), ("p", "b", "p"), ("p", "p"), ("b", "b"), ("p", "b", "b")):
            return deal, tuple(seq), nodes


def imaginary_base(seq, table) -> float:
    """Exact E[u | observed action sequence] over all deals (both sigmas known)."""
    num = den = 0.0
    for deal in DEALS:
        w, hist = 1.0 / 6.0, ""
        ok = True
        for a in seq:
            p = node_player(hist)
            pb = table[(p, deal[p], hist)]
            w *= pb if a == "b" else (1 - pb)
            hist += a
        if ok and w > 0:
            num += w * payoff(deal, seq)
            den += w
    return num / den


def run(samples=200_000, seed=20261223):
    rng = np.random.default_rng(seed)
    q_true = q_values(SIGMA)
    q_heur = q_values(SIGMA_HEUR)
    # exact game value of sigma for player 0 (mean over deals of first-node value)
    true_value = float(np.mean([first_node_value(d, SIGMA, q_true) for d in DEALS]))
    # chance-node value estimates under sigma-weighted Qhat
    v0_true = float(np.mean([first_node_value(d, SIGMA, q_true) for d in DEALS]))
    v0_heur = float(np.mean([first_node_value(d, SIGMA, q_heur) for d in DEALS]))

    est = {k: np.empty(samples) for k in ("raw", "corrected_exact_q", "corrected_heuristic_q", "imaginary_base")}
    for i in range(samples):
        deal, seq, nodes = sample_trajectory(rng, SIGMA)
        u = payoff(deal, seq)
        est["raw"][i] = u
        est["imaginary_base"][i] = imaginary_base(seq, SIGMA)
        for name, qhat, v0 in (("corrected_exact_q", q_true, v0_true),
                               ("corrected_heuristic_q", q_heur, v0_heur)):
            corr = v0 - first_node_value(deal, SIGMA, qhat)  # chance correction term
            for (node, a_obs) in nodes:
                p = node_player(node[1])
                pb = SIGMA[(p, deal[p], node[1])]
                q = qhat[node]
                corr += ((1 - pb) * q[0] + pb * q[1]) - q[a_obs]
            est[name][i] = u + corr

    summary = {}
    for name, x in est.items():
        sd = float(x.std(ddof=1))
        se = sd / math.sqrt(samples)
        summary[name] = dict(mean=float(x.mean()), sd=sd, se=se,
                             bias=float(x.mean() - true_value),
                             # sd~0 (exact-Q telescoping): z is meaningless float noise, report 0
                             z_bias=float((x.mean() - true_value) / se) if sd > 1e-12 else 0.0,
                             min=float(x.min()), max=float(x.max()))
    raw_sd = summary["raw"]["sd"]
    return dict(
        game="kuhn_poker_2p_own_implementation",
        samples=samples, seed=seed,
        true_value_player0=true_value,
        estimators=summary,
        sd_reduction_heuristic_q=float(1 - summary["corrected_heuristic_q"]["sd"] / raw_sd),
        sd_reduction_imaginary_base=float(1 - summary["imaginary_base"]["sd"] / raw_sd),
        notes=("corrected_exact_q telescopes to true_value on every trajectory (sd~0); "
               "corrected_heuristic_q uses Qhat from a different heuristic policy; "
               "imaginary_base is the separate exact conditional expectation given the "
               "action sequence (not summed with corrections)."),
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--samples", type=int, default=200_000)
    ap.add_argument("--seed", type=int, default=20261223)
    a = ap.parse_args()
    res = run(a.samples, a.seed)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    print(json.dumps(res["estimators"], indent=1))
    print("true_value", res["true_value_player0"])


if __name__ == "__main__":
    main()
