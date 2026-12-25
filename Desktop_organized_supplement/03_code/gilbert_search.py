#!/usr/bin/env python3
"""Stage 04.2 Block 7: Gilbert (2009) theorems — exact rational verification
and systematic counterexample search.

Gilbert, 'The Independent Chip Model and Risk Aversion', arXiv:0911.3100:
- Theorem 1: under ICM, a fair bet (chip expectation 0) in which only ONE
  other player can gain/lose chips strictly lowers the bettor's expected
  prize money. Conditions: prizes non-increasing by place; at least one
  player still in will earn less than the second-place prize.
- Theorem 2: under the same conditions, a player NOT involved in a fair
  two-player bet strictly gains expected prize money.
- Both fail in general for fair bets involving three or more players.
  Gilbert's counterexample: satellite paying the top 3 places 1 unit;
  stacks A=140, B=10, C=10, D=50; a fair bet where A gains 16 from B and C
  (8 each) or loses 16 to them, each with probability 1/2.  His (rounded)
  expected winnings: initial A .9952 B .5256 C .5256 D .9536; after: A
  .9914 B .5316 C .5316 D .9455 — so B and C gain (against generalised
  Thm 1) and uninvolved D loses (against generalised Thm 2).

All computations here are exact (fractions.Fraction).
"""
from __future__ import annotations

import sys
from fractions import Fraction
from itertools import combinations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import icm_exact as icm


def _fracs(stacks):
    return [Fraction(int(s)) for s in stacks]


def fair_bet_delta(stacks, payouts, i, j, amount):
    """Exact ICM equity change for a 50/50 chip-fair bet of `amount` i vs j."""
    before = icm.exact_icm_fractions(stacks, payouts)
    win = list(stacks); win[i] += amount; win[j] -= amount
    lose = list(stacks); lose[i] -= amount; lose[j] += amount
    ew = icm.exact_icm_fractions(win, payouts)
    el = icm.exact_icm_fractions(lose, payouts)
    after = [(a + b) / 2 for a, b in zip(ew, el)]
    return [a - b for a, b in zip(after, before)], before, after


def three_way_delta(stacks, payouts, main, others, amount_each):
    """A gains amount_each from each of `others`, or loses the total to them
    (split equally), 50/50.  Chip-fair for every participant."""
    before = icm.exact_icm_fractions(stacks, payouts)
    win = list(stacks); lose = list(stacks)
    total = amount_each * len(others)
    win[main] += total; lose[main] -= total
    for o in others:
        win[o] -= amount_each; lose[o] += amount_each
    ew = icm.exact_icm_fractions(win, payouts)
    el = icm.exact_icm_fractions(lose, payouts)
    after = [(a + b) / 2 for a, b in zip(ew, el)]
    return [a - b for a, b in zip(after, before)], before, after


def verify_gilbert_counterexample():
    stacks = [140, 10, 10, 50]
    payouts = [1, 1, 1, 0]
    delta, before, after = three_way_delta(stacks, payouts, 0, [1, 2], 8)
    return dict(
        stacks=stacks, payouts=payouts,
        initial={f"P{i}": str(before[i]) for i in range(4)},
        initial_float=[float(x) for x in before],
        after_float=[float(x) for x in after],
        delta={f"P{i}": str(delta[i]) for i in range(4)},
        delta_float=[float(x) for x in delta],
        gilbert_published=dict(
            initial=[0.9952, 0.5256, 0.5256, 0.9536],
            after=[0.9914, 0.5316, 0.5316, 0.9455]),
        participant_gains=[i for i in (1, 2) if delta[i] > 0],
        bystander_loses=delta[3] < 0,
    )


PAYOUT_STRUCTURES = {
    "70/30/0": [70, 30, 0],
    "50/30/20": [50, 30, 20],
    "satellite_top2": [1, 1, 0],
    "satellite_top3": [1, 1, 1],
    "winner_take_all": [1, 0, 0],
    "equal_all": [1, 1, 1],
}


def _compositions(total, parts):
    if parts == 1:
        yield (total,)
        return
    for first in range(1, total - parts + 2):
        for rest in _compositions(total - first, parts - 1):
            yield (first,) + rest


def grid_search_2player(max_total=12):
    """Check Thm1/Thm2 sign patterns for all small 3-player configurations."""
    stats = {}
    examples = {}
    for pname, payouts in PAYOUT_STRUCTURES.items():
        cnt = dict(bets=0, thm1_violations=0, thm2_violations=0,
                   participant_zero=0, bystander_zero=0)
        ex1 = ex2 = None
        for total in range(3, max_total + 1):
            for stacks in _compositions(total, 3):
                for i, j in combinations(range(3), 2):
                    bystander = ({0, 1, 2} - {i, j}).pop()
                    for amount in range(1, min(stacks[i], stacks[j]) + 1):
                        # losing the full amount must keep stacks >= 0;
                        # ICM with a zero stack is defined, GR is not.
                        delta, _, _ = fair_bet_delta(list(stacks), payouts, i, j, amount)
                        cnt["bets"] += 1
                        if delta[i] > 0 or delta[j] > 0:
                            cnt["thm1_violations"] += 1
                            ex1 = ex1 or (stacks, i, j, amount, [str(d) for d in delta])
                        if delta[i] == 0 and delta[j] == 0:
                            cnt["participant_zero"] += 1
                        if delta[bystander] < 0:
                            cnt["thm2_violations"] += 1
                            ex2 = ex2 or (stacks, i, j, amount, [str(d) for d in delta])
                        if delta[bystander] == 0:
                            cnt["bystander_zero"] += 1
        stats[pname] = cnt
        examples[pname] = dict(thm1=ex1, thm2=ex2)
    return dict(structures=stats, examples=examples)


def grid_search_3player(max_total=14):
    """Search for violations of the generalised theorems for 3-way bets."""
    structures = {
        "satellite_top3_4p": [1, 1, 1, 0],
        "70/30_4p": [70, 30, 0, 0],
        "50/30/20_4p": [50, 30, 20, 0],
    }
    out = {}
    for pname, payouts in structures.items():
        cnt = dict(bets=0, participant_gain=0, bystander_loss=0, both=0)
        ex_gain = ex_loss = None
        for total in range(4, max_total + 1):
            for stacks in _compositions(total, 4):
                for amount in range(1, min(stacks[1], stacks[2], stacks[0] // 2) + 1):
                    delta, _, _ = three_way_delta(list(stacks), payouts, 0, [1, 2], amount)
                    cnt["bets"] += 1
                    gain = any(delta[k] > 0 for k in (1, 2))
                    loss = delta[3] < 0
                    if gain:
                        cnt["participant_gain"] += 1
                        ex_gain = ex_gain or (stacks, amount, [str(d) for d in delta])
                    if loss:
                        cnt["bystander_loss"] += 1
                        ex_loss = ex_loss or (stacks, amount, [str(d) for d in delta])
                    if gain and loss:
                        cnt["both"] += 1
        out[pname] = dict(counts=cnt, example_participant_gain=ex_gain,
                          example_bystander_loss=ex_loss)
        print(pname, cnt, flush=True)
    return out


if __name__ == "__main__":
    import json
    res = dict(gilbert=verify_gilbert_counterexample())
    print("Gilbert counterexample (exact):")
    print(" initial", [round(x, 6) for x in res["gilbert"]["initial_float"]])
    print(" after  ", [round(x, 6) for x in res["gilbert"]["after_float"]])
    print(" delta  ", [round(x, 6) for x in res["gilbert"]["delta_float"]])
    res["grid_2player"] = grid_search_2player()
    for k, v in res["grid_2player"]["structures"].items():
        print(k, v, flush=True)
    res["grid_3player"] = grid_search_3player()
    if len(sys.argv) > 1:
        # examples may contain tuples -> json via default=str on those fields
        Path(sys.argv[1]).write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
        print("WROTE", sys.argv[1])
