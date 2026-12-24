#!/usr/bin/env python3
"""Independent cross-check of blackjack2deck_dp.

Deliberately different implementation choices:
- 13 ranks (T/J/Q/K separate), counts as a 13-tuple;
- dealer distribution by recursion over tuple counts;
- player optimal EV for NON-pair hands only (hit/stand/double), no splits;
- no shared code with blackjack2deck_dp except the game rules.
Compares against the optimized DP for a grid of non-pair initial hands.
"""
from __future__ import annotations

import sys
from functools import lru_cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import blackjack2deck_dp as bj

VAL = (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 10, 10, 10)  # A=1


def best(low, aces):
    if aces and low + 10 <= 21:
        return low + 10, True
    return low, False


@lru_cache(maxsize=None)
def dealer_play(counts, low, aces):
    b, soft = best(low, aces)
    if low > 21:
        return (0.0,) * 5 + (1.0,)
    if b >= 17 and not (soft and b == 17):
        out = [0.0] * 6
        out[b - 17] = 1.0
        return tuple(out)
    tot = sum(counts)
    acc = [0.0] * 6
    for r in range(13):
        c = counts[r]
        if not c:
            continue
        nc = list(counts); nc[r] -= 1
        sub = dealer_play(tuple(nc), low + VAL[r], aces + (r == 0))
        p = c / tot
        for k in range(6):
            acc[k] += p * sub[k]
    return tuple(acc)


def dealer_dist13(up13):
    counts = [8] * 13
    counts[up13] -= 1
    counts = tuple(counts)
    tot = sum(counts)
    acc = [0.0] * 7
    for r in range(13):
        c = counts[r]
        if not c:
            continue
        if (up13 == 0 and VAL[r] == 10) or (VAL[up13] == 10 and r == 0):
            acc[0] += c / tot
            continue
        nc = list(counts); nc[r] -= 1
        sub = dealer_play(tuple(nc), VAL[up13] + VAL[r], (up13 == 0) + (r == 0))
        for k in range(6):
            acc[k + 1] += (c / tot) * sub[k]
    return tuple(acc)


def stand_payoff(player_best, dist):
    ev = -dist[0]
    for k, p in enumerate(dist[1:]):
        d = 17 + k
        if k == 5:
            ev += p
        elif player_best > d:
            ev += p
        elif player_best < d:
            ev -= p
    return ev


@lru_cache(maxsize=None)
def player_opt(counts, up13, low, aces, can_double):
    """Optimal EV (no splits) with 13-rank tuple counts."""
    b, _soft = best(low, aces)
    ev_stand = stand_payoff(b, _dist_cached(counts, up13))
    tot = sum(counts)
    # hit
    ev_hit = 0.0
    for r in range(13):
        c = counts[r]
        if not c:
            continue
        nc = list(counts); nc[r] -= 1
        nlow, naces = low + VAL[r], aces + (r == 0)
        if nlow > 21:
            ev_hit += (c / tot) * -1.0
        else:
            ev_hit += (c / tot) * player_opt(tuple(nc), up13, nlow, naces, False)
    best_ev = max(ev_stand, ev_hit)
    if can_double:
        ev_d = 0.0
        for r in range(13):
            c = counts[r]
            if not c:
                continue
            nc = list(counts); nc[r] -= 1
            nlow, naces = low + VAL[r], aces + (r == 0)
            if nlow > 21:
                ev_d += (c / tot) * -2.0
            else:
                nb, _ = best(nlow, naces)
                ev_d += (c / tot) * 2.0 * stand_payoff(nb, _dist_cached(tuple(nc), up13))
        best_ev = max(best_ev, ev_d)
    return best_ev


@lru_cache(maxsize=None)
def _dist_cached(counts, up13):
    """Dealer dist given remaining counts (upcard already removed)."""
    tot = sum(counts)
    acc = [0.0] * 7
    for r in range(13):
        c = counts[r]
        if not c:
            continue
        if (up13 == 0 and VAL[r] == 10) or (VAL[up13] == 10 and r == 0):
            acc[0] += c / tot
            continue
        nc = list(counts); nc[r] -= 1
        sub = dealer_play(tuple(nc), VAL[up13] + VAL[r], (up13 == 0) + (r == 0))
        for k in range(6):
            acc[k + 1] += (c / tot) * sub[k]
    return tuple(acc)


def naive_initial_ev(i1, i2, up):
    """i1,i2,up in optimized-DP type indices (9=T). T expands to rank 9 (10)."""
    counts = [8] * 13
    # DP type 9 (T) = ranks 9..12 each 8 cards; fixing one T removes from rank 9 representative
    for t in (i1, i2, up):
        counts[t] -= 1
    counts = tuple(counts)
    if {i1, i2} == {0, 9}:
        # player blackjack pays 3:2, pushes against dealer BJ
        return 1.5 * (1.0 - _dist_cached(counts, up)[0])
    low = VAL[i1] + VAL[i2]
    aces = (i1 == 0) + (i2 == 0)
    return player_opt(counts, up, low, aces, True)


def compare(cases):
    rows = []
    for (i1, i2, up) in cases:
        a = bj.initial_hand_ev(i1, i2, up, 2)
        b = naive_initial_ev(i1, i2, up)
        rows.append(dict(hand=(i1, i2), up=up, dp=a, naive=b, absdiff=abs(a - b)))
        print(f"hand {(i1,i2)} vs {up}: dp={a:.8f} naive={b:.8f} diff={abs(a-b):.2e}", flush=True)
    return rows


if __name__ == "__main__":
    cases = [(9, 5, 9), (9, 6, 9), (9, 9, 9), (0, 7, 5), (0, 9, 5),
             (4, 5, 9), (1, 8, 0), (2, 3, 5), (0, 5, 9), (8, 2, 0)]
    rows = compare(cases)
    print("max |diff| =", max(r["absdiff"] for r in rows))
