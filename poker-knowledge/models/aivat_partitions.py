"""Exact two-player AIVAT, Burch et al. AAAI 2018 pp. 951-953, Eq. 1.

Fixed strategy profiles, not equilibrium claims. For one-sided estimates the
record includes P1's hole card even on a fold. Unknown strategy probabilities
are used only for the outer distribution of observations. Q is a fixed prior.
"""
from collections import defaultdict
from math import fsum, sqrt
import argparse
import json
from pathlib import Path

import numpy as np
import pyspiel
from aivat_smoke import SIGMA, SIGMA_HEUR


def policies(game):
    if game.get_type().short_name == 'kuhn_poker':
        def kuhn(state, heuristic):
            p = state.current_player()
            history = state.history()
            seq = ''.join('pb'[a] for a in history[2:])
            prob = (SIGMA_HEUR if heuristic else SIGMA)[p, history[p], seq]
            return {0: 1-prob, 1: prob}
        return kuhn
    profiles = []
    for iterations in (20, 3):
        solver = pyspiel.CFRPlusSolver(game)
        for _ in range(iterations):
            solver.evaluate_and_update_policy()
        profiles.append(solver.tabular_average_policy())
    return lambda state, heuristic: profiles[int(heuristic)].action_probabilities(state)


def paired_mc(observations, truth, seed, n=200000, resamples=2000):
    """IID hands. Resample their joint raw/AIVAT outcome, preserving pairing."""
    weights, raw, _, est = np.asarray(observations).T
    rng = np.random.default_rng(seed)
    sample = rng.multinomial(n, weights / weights.sum())
    mean = float(sample @ est/n)
    centered = est-mean
    se = float(np.sqrt((sample @ centered**2)/(n*(n-1))))

    def reduction(counts):
        def sd(x):
            return np.sqrt(np.maximum(0., counts @ (x*x)/n - (counts @ x/n)**2))
        return 1-sd(centered)/sd(raw)

    boot = []
    for offset in range(0, resamples, 32):
        boot.extend(reduction(rng.multinomial(n, sample/n, size=min(32, resamples-offset))))
    return dict(seed=seed, n=n, mean=mean, se=se, z=(mean-truth)/se,
                sd_reduction=float(reduction(sample)), bootstrap_reps=resamples,
                ci95=np.quantile(boot, [.025, .975]).tolist())


def enumerate_game(name, both_known, exact_q=False, opponent_override=None, seed=None):
    if name not in ("kuhn_poker", "leduc_poker") or (exact_q and not both_known):
        raise ValueError("use a supported game and exact Q only for the full profile")
    if both_known and opponent_override is not None:
        raise ValueError("override applies only to the unknown player")
    game = pyspiel.load_game(name, {'players': 2})
    policy = policies(game)
    # H is indexed by public history, and P1's private card when P1 is unknown.
    # W uses that same observable history at a terminal. Missing chance actions
    # have zero probability. Private deals integrated by W get zero correction.
    parts = defaultdict(lambda: defaultdict(list))
    terminal = defaultdict(list)
    last_h = {}
    unknown_path = {}
    table = {}

    def walk(st, known_reach, actual_reach, corrections, unknown):
        h = tuple(st.history())
        visible = (len(h), h[2:], h[1] if len(h) >= 2 and not both_known else None)
        if st.is_terminal():
            u = st.returns()[0]
            terminal[visible].append((known_reach, actual_reach, u, corrections))
            pair = (corrections[-1][0], unknown)
            if last_h.setdefault(visible, pair) != pair:
                raise ValueError('W has incompatible last H or opponent actions')
            return u
        chance = st.is_chance_node()
        known = chance or both_known or st.current_player() == 0
        if chance:
            probs = proxy = dict(st.chance_outcomes())
        else:
            probs = policy(st, False)
            if not known and opponent_override is not None:
                probs = opponent_override(st)
            table[st.information_state_string()] = sorted(probs.items())
            proxy = probs if exact_q else policy(st, True)
        if known and unknown_path.setdefault(visible, unknown) != unknown:
            raise ValueError('opponent reach varies inside H')
        ev = []
        for action, prob in probs.items():
            if prob <= 0:
                raise ValueError('this experiment requires fully mixed profiles')
            path = corrections + ((visible, action),) if known else corrections
            od = unknown if known else unknown + ((st.information_state_string(), action),)
            weight = known_reach * (prob if known else 1.)
            q = walk(st.child(action), weight, actual_reach*prob, path, od)
            if known:
                hidden_deal = len(h) == 0 or (both_known and len(h) == 1)
                parts[visible][action].append((weight, 0. if hidden_deal else q))
            ev.append(proxy[action] * q)
        return fsum(ev)

    walk(game.new_initial_state(), 1., 1., (), ())
    correction = {}
    for part, rows in parts.items():
        denom = {a: fsum(r for r, _ in terms) for a, terms in rows.items()}
        numer = {a: fsum(r*q for r, q in terms) for a, terms in rows.items()}
        before = fsum(numer.values()) / fsum(denom.values())
        for a in rows:
            correction[part, a] = before - numer[a]/denom[a]
    moments = defaultdict(list)
    observations = []
    for group in terminal.values():
        base = fsum(r*u for r, _, u, _ in group) / fsum(r for r, *_ in group)
        for _, prob, raw, path in group:
            adjust = fsum(correction[k] for k in path)
            observations.append((prob, raw, base, base+adjust))
            for part, a in path:
                moments[part].append(prob*correction[part, a])
    truth = pyspiel.expected_returns(game.new_initial_state(), pyspiel.TabularPolicy(table), -1, True)[0]
    stats = {}
    for i, label in enumerate(('raw', 'imaginary', 'aivat'), start=1):
        mean = fsum(z[0]*z[i] for z in observations)
        sd = sqrt(fsum(z[0]*(z[i]-mean)**2 for z in observations))
        stats[label] = dict(mean=mean, sd=sd, bias=mean-truth)
    mc = paired_mc(observations, truth, seed) if seed is not None and not exact_q else None
    return dict(mc=mc, game=name, known='both' if both_known else 'P0', exact_q=exact_q,
                terminals=len(observations), H=len(parts), W=len(terminal),
                probability=fsum(z[0] for z in observations), reference_ev=truth,
                max_abs_mean_correction=max(abs(fsum(vals)) for vals in moments.values()),
                sd_reduction=1-stats['aivat']['sd']/stats['raw']['sd'], **stats)


def run():
    return [enumerate_game(game, both, exact, seed=20261224+2*i+int(both))
            for i, game in enumerate(('kuhn_poker', 'leduc_poker'))
            for both, exact in ((False, False), (True, False), (True, True))]


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    args = parser.parse_args()
    args.out.write_text(json.dumps(run(), indent=2, allow_nan=False)+'\n', encoding='utf8')
