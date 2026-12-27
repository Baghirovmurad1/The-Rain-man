"""Small deterministic checks for variance, abstraction and stability."""
import json
import math
import random
from pathlib import Path
import numpy as np
from .game import compile_game, from_open_spiel, TERMINAL
from .cpu import Solver, traverse
from .metrics import quality
from .vr import exact_baseline, sample_update
from .cards import parse, DECK
from .preflop import build, Checkdown
from .abstraction import lift_single_raise


def paths(g):
    result = []
    def visit(i, path):
        if g.owner[i] == TERMINAL:
            result.append(path)
            return
        a, b = g.offsets[i:i+2]
        for j, c in enumerate(g.children[a:b]):
            visit(int(c), path + [j])
    visit(0, [])
    return result


def variance(g):
    p = g.uniform()
    result = []
    for player in range(g.players):
        oracle, _ = exact_baseline(g, p, player)
        target, _, value = traverse(g, p, player)
        for label, base in (("zero", np.zeros_like(oracle)), ("oracle", oracle)):
            mean, square = np.zeros(g.nslots), np.zeros(g.nslots)
            ev = ev2 = mass = 0.0
            for path in paths(g):
                d, v, _, w = sample_update(g, p, player, None, base, forced=iter(path))
                mean += w*d
                square += w*d*d
                ev += w*v
                ev2 += w*v*v
                mass += w
            result.append({"player": player, "baseline": label, "probability_mass": mass,
                           "max_regret_bias": float(np.max(np.abs(mean-target))),
                           "root_value_bias": float(ev-value),
                           "root_value_variance": max(0.0, ev2-ev*ev),
                           "sum_regret_variance": float(np.maximum(square-mean*mean, 0).sum())})
    return result


def entropy_step(p, u, eta):
    if eta <= 0 or np.any(p <= 0) or not np.isclose(sum(p), 1):
        raise ValueError("positive normalized policy and step size required")
    z = np.log(p) + eta*u
    z -= z.max()
    q = np.exp(z)
    return q / q.sum()


def stability(g):
    rng = random.Random(81)
    eps = .01
    import copy
    import pyspiel
    spec = from_open_spiel(pyspiel.load_game("kuhn_poker"))
    other = copy.deepcopy(spec)
    for n in other["nodes"]:
        if n["owner"] == TERMINAL:
            d = rng.uniform(-eps, eps)
            n["payoff"][0] += d
            n["payoff"][1] -= d
    h = compile_game(other)
    x = quality(g, g.uniform(), zero_sum=True)["exploitability"]
    y = quality(h, h.uniform(), zero_sum=True)["exploitability"]
    p, u = np.array([.2, .3, .5]), np.array([1., -2., .5])
    q = entropy_step(p, u, .7)
    kl = float(q @ np.log(q/p))
    return {"payoff_perturbation": eps, "exploitability_change": abs(x-y),
            "bound": 2*eps, "entropy_example": {"before": p.tolist(), "after": q.tolist(),
            "utility_gain": float((q-p) @ u), "kl": kl, "eta": .7}}


def grid():
    cards = random.Random(57).sample(DECK, 13)
    ranges = [{tuple(sorted(cards[5:7])): 1, tuple(sorted(cards[7:9])): 1},
              {tuple(sorted(cards[9:11])): 1, tuple(sorted(cards[11:13])): 1}]
    c = Checkdown(board=tuple(cards[:5]), samples=None)
    small = compile_game(build((1000, 1000), ranges, c, open_to=(250,), max_raises=1))
    large = compile_game(build((1000, 1000), ranges, c, open_to=(200, 250, 400, 600), max_raises=1))
    s = Solver(small)
    for _ in range(100):
        s.step()
    return {"seed": 57, "board": cards[:5], "ranges": [[(list(h), w) for h, w in r.items()] for r in ranges],
            "iterations": 100, "abstract": quality(small, s.average(), zero_sum=True),
            "expanded": quality(large, lift_single_raise(small, large, s.average()), zero_sum=True),
            "transfer": "nearest prior raise; new actions receive zero probability"}


def main():
    import pyspiel
    g = compile_game(from_open_spiel(pyspiel.load_game("kuhn_poker")))
    data = {"schema": "rainman.experiments/1", "kuhn_sha256": g.sha256,
            "variance": variance(g), "stability": stability(g), "grid": grid()}
    path = Path("stage06/data/experiments.json")
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")
    print(path)


if __name__ == "__main__":
    main()
