"""Full-tree regressions for the simulator estimator, independent of its reach tables."""
import math
from fractions import Fraction

import pytest

import leduc3p_cfr as game
from aivat_experiment import Aivat


@pytest.fixture(scope="module")
def tree():
    return game.build_leduc_3p()


@pytest.fixture(scope="module")
def heuristics(tree):
    # Freeze before choosing the unknown strategy. No target-profile fit.
    baseline = Aivat(tree)
    return (baseline.make_u("zero"), baseline.make_u("perturbed", 0.5, seed=20261224))


def profile(tree, seat, style):
    rows = game.uniform_profile(tree)
    if style in ("known", "uniform"):
        return rows
    for i, (actor, rank, _, _) in enumerate(tree.infoset_keys):
        if actor != seat:
            continue
        legal = tree.infoset_actions[i]
        target = ("f", "c", "r")[rank] if style == "card" else "c"
        if target not in legal:
            target = "c"
        rows[i] = [p * 0.2 for p in rows[i]]
        rows[i][game.ACT[target]] += 0.8
    return rows


def histories(tree, sigma):
    """Rational probability products along every path, including both deal stages."""
    probabilities = [[Fraction(p).limit_denominator(120) for p in row] for row in sigma]

    def walk(h, prob, path, actions):
        if tree.kind[h] == 2:
            yield prob, h, path, actions
            return
        for j, child in enumerate(tree.children[h]):
            if tree.kind[h] == 0:
                p = Fraction(tree.probs[h][j]).limit_denominator(120)
                yield from walk(child, prob * p, path + [("chance", h, j)], actions)
            else:
                actor, i, a = tree.player[h], tree.infoset[h], tree.actions[h][j]
                p = probabilities[i][game.ACT[a]]
                yield from walk(child, prob * p, path + [("player", h, a, i, actor)],
                                actions + [(actor, a)])

    yield from walk(tree.root, Fraction(1), [], [])


@pytest.mark.parametrize("kind", [0, 1, 2])
def test_first_reach_lookup(tree, kind):
    engine = Aivat(tree, unknown_player=2)
    # Test an actual cold lookup, including a terminal other than the last node.
    del engine._pa_reach_arr
    node = tree.kind.index(kind)
    first = engine._pa_reach(node)
    assert first == engine._pa_reach(node)
    assert engine._pa_reach(tree.root) == 1.0


@pytest.mark.parametrize("seat", [0, 1, 2])
@pytest.mark.parametrize("style", ["known", "uniform", "passive", "card"])
def test_full_tree(tree, heuristics, seat, style):
    sigma = profile(tree, seat, style)
    engine = Aivat(tree, sigma, None if style == "known" else seat)
    if style == "card":
        # Holding known policies fixed, private opponent probabilities cannot
        # enter either the aggregation weights or the choice of groups.
        uniform = Aivat(tree, unknown_player=seat)
        assert engine.base_by_sig == uniform.base_by_sig
        assert engine.terminal_signature == uniform.terminal_signature
    tables = [(*engine.correction_tables(u), u) for u in heuristics]
    mass = ev = Fraction(0)
    fields = ("raw", "base", "base_chance", "base_player", "aivat")
    weighted = [{key: [] for key in fields} for _ in tables]
    for count, (p, terminal, path, actions) in enumerate(histories(tree, sigma), 1):
        mass += p
        ev += p * Fraction(tree.payoff[terminal][0]).limit_denominator(6)
        for sums, args in zip(weighted, tables):
            estimates = engine.estimate(terminal, path, actions, *args)
            for key in fields:
                sums[key].append(float(p) * estimates[key])
    assert count == 33714 and mass == 1
    target = float(ev)
    assert abs(engine.true_value - target) < 1e-10
    for heuristic, sums in zip(("zero", "perturbed"), weighted):
        assert sums["base"] != sums["raw"]
        if heuristic == "perturbed":
            assert sums["base_chance"] != sums["base"]
            assert sums["base_player"] != sums["base"]
        errors = {key: math.fsum(values) - target for key, values in sums.items()}
        print(style, seat, heuristic, "EV", target, "errors", errors)
        assert all(abs(error) < 1e-10 for error in errors.values()), errors
