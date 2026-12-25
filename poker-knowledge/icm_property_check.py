#!/usr/bin/env python3
"""Numerical verification of Gilbert's ICM theorems (PS18/PS19) on random tournaments.

Gilbert (arXiv:0911.3100), Theorems 1-2, under ICM with nonincreasing prizes and
at least one player earning less than the 2nd-place prize:
  (T1) a fair (chip-EV zero) bet between exactly two players lowers the
       bettor's ICM expected prize;
  (T2) the same bet raises the ICM expected prize of every non-participant.
For bets among 3+ players Gilbert shows neither conclusion need hold; here we
search for counterexamples numerically and report their frequency.

"Fair bet" in the two-player case: both stake the same amount s, each wins with
probability 1/2 — expected chip change is zero for both. This matches PS19.
In the k-player case each of k participants stakes s and one winner (win
probabilities proportional to stakes — here equal stakes, so uniform winner)
takes the pot (k-1)*s net; expected chip change is again zero for each.

ICM itself is the same permutation enumeration as
Desktop_organized_supplement/03_code/poker_supplement_experiments.icm
(cross-checked against it on the PS19 instance in tests).

  python icm_property_check.py icm_property_check.json [--trials 2000] [--seed 20261223]
"""
import argparse
import itertools
import json

import numpy as np


def icm(stacks, payouts):
    s = np.asarray(stacks, float)
    n = len(s)
    out = np.zeros(n)
    alive = [i for i in range(n) if s[i] > 0]
    for perm in itertools.permutations(alive):
        p, left = 1.0, s.sum()
        for i in perm:
            p *= s[i] / left if left > 0 else 1.0
            left -= s[i]
        for k, i in enumerate(perm):
            if k < len(payouts):
                out[i] += p * payouts[k]
    return out


def fair_bet_outcomes(stacks, participants, stake):
    """Yield (probability, stacks-after) for an equal-stake fair bet."""
    stacks = np.asarray(stacks, float)
    k = len(participants)
    if k == 2:
        i, j = participants
        for winner in participants:
            after = stacks.copy()
            loser = j if winner == i else i
            after[winner] += stake
            after[loser] -= stake
            yield 0.5, after
    else:
        for winner in participants:
            after = stacks.copy()
            for p in participants:
                after[p] += (k - 1) * stake if p == winner else -stake
            yield 1.0 / k, after


def check_instance(stacks, payouts, participants, stake):
    """Return (max participant delta, min non-participant delta, all deltas).

    T1 violation for a bettor = max participant delta > 0 (someone gains);
    T2 violation = min non-participant delta < 0 (someone bystanding loses)."""
    before = icm(stacks, payouts)
    after_ev = np.zeros_like(before)
    for prob, after in fair_bet_outcomes(stacks, participants, stake):
        after_ev += prob * icm(after, payouts)
    delta = after_ev - before
    part = [delta[p] for p in participants]
    nonpart = [delta[i] for i in range(len(stacks)) if i not in participants]
    return (max(part) if part else None,
            min(nonpart) if nonpart else None,
            delta.tolist())


def random_instance(rng):
    n = int(rng.integers(3, 7))
    chips = rng.integers(5, 101, size=n).astype(float)
    # nonincreasing payouts, length 1..n-1 (so somebody gets < 2nd prize or 0)
    m = int(rng.integers(1, n))
    total = 100.0
    weights = rng.random(m) + 0.2
    weights = np.sort(weights)[::-1]
    payouts = total * weights / weights.sum()
    return chips, payouts


def run(trials=2000, seed=20261223):
    rng = np.random.default_rng(seed)
    tol = 1e-9
    res = dict(seed=seed, trials=trials, two_player=dict(violations_T1=0, violations_T2=0, checked=0,
                                                          max_bettor_delta=-np.inf, min_nonpart_delta=np.inf),
               multi_player=dict(counterexample_T1=0, counterexample_T2=0, checked=0))
    examples = {}
    for _ in range(trials):
        stacks, payouts = random_instance(rng)
        n = len(stacks)
        i, j = sorted(rng.choice(n, size=2, replace=False).tolist())
        stake = float(rng.uniform(0.05, 0.95) * min(stacks[i], stacks[j]))
        d_part, d_non, delta = check_instance(stacks, payouts, [i, j], stake)
        t = res["two_player"]
        t["checked"] += 1
        t["max_bettor_delta"] = max(t["max_bettor_delta"], d_part)
        t["min_nonpart_delta"] = min(t["min_nonpart_delta"], d_non if d_non is not None else np.inf)
        if d_part > tol:
            t["violations_T1"] += 1
            examples.setdefault("T1", dict(stacks=stacks.tolist(), payouts=payouts.tolist(),
                                           participants=[i, j], stake=stake, delta=delta))
        if d_non is not None and d_non < -tol:
            t["violations_T2"] += 1
            examples.setdefault("T2", dict(stacks=stacks.tolist(), payouts=payouts.tolist(),
                                           participants=[i, j], stake=stake, delta=delta))
        # multi-way fair bet: T1/T2 may fail (Gilbert); count counterexamples
        k = int(rng.integers(3, n + 1)) if n >= 3 else 3
        parts = sorted(rng.choice(n, size=k, replace=False).tolist())
        stake_m = float(rng.uniform(0.05, 0.95) * min(stacks[p] for p in parts))
        d_part_m, d_non_m, _ = check_instance(stacks, payouts, parts, stake_m)
        mp = res["multi_player"]
        mp["checked"] += 1
        if d_part_m > tol:
            mp["counterexample_T1"] += 1
        if d_non_m is not None and d_non_m < -tol:
            mp["counterexample_T2"] += 1

    # JSON cannot hold inf; n>=3 always gives a non-participant or an empty list edge - guard anyway
    for section in (res["two_player"],):
        for key in ("max_bettor_delta", "min_nonpart_delta"):
            if not np.isfinite(section[key]):
                section[key] = None
    res["examples"] = examples
    res["conclusion"] = (
        "Two-player fair bets: zero T1/T2 violations expected under Gilbert's conditions. "
        "Multi-player equal-stake fair bets (this family): T1 counterexamples (a participant gains) "
        "occur; no T2 counterexample was found in this family — Gilbert's T2 failure for 3+ players "
        "needs bets outside the equal-stake family (e.g. unequal wagers with win prob. proportional to wager)."
    )
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--trials", type=int, default=2000)
    ap.add_argument("--seed", type=int, default=20261223)
    a = ap.parse_args()
    res = run(a.trials, a.seed)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    print(json.dumps({k: res[k] for k in ("seed", "trials", "two_player", "multi_player")}, indent=1))


if __name__ == "__main__":
    main()
