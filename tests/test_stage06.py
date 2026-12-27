"""Stage 06 numerical and rule regressions."""
from copy import deepcopy
from fractions import Fraction
from itertools import combinations, permutations
import random
import sys
from pathlib import Path

import numpy as np
import pytest

from stage06 import betting as b
from stage06.cards import (DECK, parse, rank5, rank7, normalize_range, joint_ranges,
                           suit_symmetries, permute_hand, equity)
from stage06.cpu import Solver, bininary_factors, traverse
from stage06.game import compile_game, from_open_spiel, from_leduc_tree
from stage06.metrics import quality, reference_update
from stage06.preflop import build, Checkdown, icm


@pytest.fixture(scope="module")
def kuhn():
    import pyspiel
    return compile_game(from_open_spiel(pyspiel.load_game("kuhn_poker")), constant_sum=0)


def test_kuhn_reference(kuhn):
    import pyspiel
    g = kuhn
    q = quality(g, g.uniform(), zero_sum=True)
    assert q["values"][0] == pytest.approx(1/8, abs=1e-12)
    assert q["nash_conv"] == pytest.approx(11/12, abs=1e-12)
    assert q["exploitability"] == pytest.approx(pyspiel.exploitability(
        pyspiel.load_game("kuhn_poker"), pyspiel.UniformRandomPolicy(pyspiel.load_game("kuhn_poker"))))


@pytest.mark.parametrize("method", ["cfrplus", "dcfr", "bininary"])
def test_native_matches_independent(kuhn, method):
    rng = np.random.default_rng(123)
    p = rng.random(kuhn.nslots)
    p /= np.repeat(np.add.reduceat(p, kuhn.info_offsets[:-1]), np.diff(kuhn.info_offsets))
    for player in range(2):
        d, r, v = traverse(kuhn, p, player)
        rd, rr, rv = reference_update(kuhn, p, player)
        np.testing.assert_allclose(d, rd, atol=1e-12, rtol=0)
        mask = kuhn.info_owner == player
        np.testing.assert_allclose(r[mask], rr[mask], atol=1e-12, rtol=0)
        assert v == pytest.approx(rv, abs=1e-12)
    solver = Solver(kuhn, method)
    for _ in range(200):
        solver.step()
    assert quality(kuhn, solver.average(), zero_sum=True)["exploitability"] < .03
    assert np.isfinite(solver.current()).all()


def test_bininary_resets():
    for t in (0, 1, 4, 16, 64, 256):
        assert bininary_factors(t)[2] == 0
    assert bininary_factors(5)[2] == pytest.approx(1/8)


def test_validation():
    import pyspiel
    spec = from_open_spiel(pyspiel.load_game("kuhn_poker"))
    broken = deepcopy(spec)
    broken["nodes"][0]["edges"][0]["prob"] = -1
    with pytest.raises(ValueError):
        compile_game(broken)
    broken = deepcopy(spec)
    broken["nodes"][0]["edges"][0]["child"] = 0
    with pytest.raises(ValueError):
        compile_game(broken)
    assert compile_game(spec).sha256 == compile_game(spec).sha256


def test_leduc_reference():
    import pyspiel
    game = pyspiel.load_game("leduc_poker")
    g = compile_game(from_open_spiel(game), constant_sum=0)
    assert quality(g, g.uniform(), zero_sum=True)["exploitability"] == pytest.approx(
        pyspiel.exploitability(game, pyspiel.UniformRandomPolicy(game)), abs=1e-10)


def test_multiplayer_reference():
    import leduc3p_cfr as ref
    t = ref.build_leduc_3p()
    g = compile_game(from_leduc_tree(t), constant_sum=0)
    q = quality(g, g.uniform())
    assert q["nash_conv"] == pytest.approx(ref.nashconv(t, ref.uniform_profile(t)), abs=1e-9)
    assert len(q["deviation_gains"]) == 3


def test_rank7_independent_and_suits():
    rng = random.Random(183)
    for _ in range(500):
        hand = tuple(rng.sample(DECK, 7))
        value = rank7(hand)
        assert value == max(rank5(c) for c in combinations(hand, 5))
        for p in (tuple(range(4)), (2, 0, 3, 1)):
            assert rank7(permute_hand(hand, p)) == value
    assert rank7(parse("AsKsQsJsTs2c2d"))[0] == 8
    assert rank7(parse("As2d3c4h5sKdQd")) == (4, 5)


def test_pokerkit_crosscheck():
    from pokerkit import StandardHighHand
    rng = random.Random(7)
    for _ in range(200):
        a, c = tuple(rng.sample(DECK, 7)), tuple(rng.sample(DECK, 7))
        def notation(x):
            from stage06.cards import RANKS, SUITS
            return "".join(RANKS[i//4]+SUITS[i%4] for i in x)
        x, y = StandardHighHand.from_game(notation(a)), StandardHighHand.from_game(notation(c))
        assert (rank7(a) > rank7(c)) == (x > y)
        assert (rank7(a) == rank7(c)) == (x == y)


def test_blockers_bunching_and_symmetry():
    a = {parse("AsKh"): 1, parse("AcKd"): 1}
    c = {parse("AsQh"): 1, parse("2c3d"): 1}
    dead = {parse("Ac4c"): 1}
    plain = joint_ranges([a, c])
    with_dead = joint_ranges([a, c], folded=[dead])
    assert sum(plain.values()) == pytest.approx(1)
    assert sum(with_dead.values()) == pytest.approx(1)
    assert plain != with_dead
    assert all(not set(x) & set(y) for x, y in with_dead)
    assert normalize_range(a, parse("As")) == {tuple(sorted(parse("AcKd"))): 1}
    assert len(suit_symmetries((), [{parse("AsKs"): 1}])) == 6
    assert len(suit_symmetries(parse("2c7d9h"), [{parse("AsKs"): 1}])) == 1
    with pytest.raises(ValueError):
        equity(parse("AsKs"), parse("AsQd"))


def test_betting_min_raise_and_refund():
    s = b.start((10000, 10000))
    assert s.turn == 0 and b.bounds(s)[:3] == (50, 200, 10000)
    with pytest.raises(ValueError):
        b.play(s, ("raise", 150))
    s = b.play(s, ("raise", 250))
    assert b.bounds(s)[1] == 400
    s = b.play(s, ("fold", 0))
    assert s.closed and s.total == (100, 100)
    net, rake = b.settle(s)
    assert net == (100, -100) and rake == 0


def test_short_allin_does_not_reopen():
    s = b.start((10000, 320, 10000))
    assert s.turn == 2
    s = b.play(s, ("raise", 250))
    s = b.play(s, ("call", 200))
    s = b.play(s, ("raise", 320))
    assert s.turn == 2 and not b.bounds(s)[3]
    s = b.play(s, ("call", 70))
    assert s.turn == 0 and not b.bounds(s)[3]


def test_side_pots_rake_and_odd_chips():
    s = b.start((100, 200, 300), small_blind=5, big_blind=10)
    s = b.play(s, ("raise", 300))
    s = b.play(s, ("call", 95))
    s = b.play(s, ("call", 190))
    assert s.closed and s.total == (100, 200, 200)
    net, rake = b.settle(s, (3, 2, 1), Fraction(1, 10), 20)
    assert net == (180, 0, -200) and rake == 20
    assert sum(net) + rake == 0
    tied, _ = b.settle(s, (2, 2, 1))
    assert sum(tied) == 0


def test_hu_preflop_and_icm():
    ranges = [{parse("AsKs"): 1, parse("AhAd"): 1}, {parse("QcQd"): 1}]
    continuation = Checkdown(board=parse("2c7d9hJsTc"),
                             samples=None)
    spec = build((1000, 1000), ranges, continuation, max_raises=1)
    g = compile_game(spec, constant_sum=0)
    solver = Solver(g)
    for _ in range(200):
        solver.step()
    assert quality(g, solver.average(), zero_sum=True)["exploitability"] < .5
    assert sum(icm([50, 30, 20], [70, 30])) == pytest.approx(100)
    tournament = Checkdown(board=parse("2c7d9hJsTc"), samples=None, prizes=[70, 30])
    gs = compile_game(build((1000, 1000), ranges, tournament, max_raises=1), constant_sum=0)
    assert len(gs.owner) == len(g.owner)


def test_six_max_public_rules():
    hands = ["AsKs", "QhQd", "JcJd", "ThTd", "9c9d", "8c8d"]
    ranges = [{parse(h): 1} for h in hands]
    c = Checkdown(board=parse("2c3d4h5s6c"), samples=None)
    g = compile_game(build((1000,)*6, ranges, c, small_blind=5, big_blind=10,
                           open_to=(25,), max_raises=1), constant_sum=0)
    assert g.players == 6
    assert sum(quality(g, g.uniform())["values"]) == pytest.approx(0, abs=1e-9)


def test_generated_betting_conserves_chips():
    rng = random.Random(42)
    for _ in range(300):
        n = rng.choice((2, 3, 6))
        initial = tuple(rng.randrange(20, 1000) for _ in range(n))
        s = b.start(initial, small_blind=5, big_blind=10, ante=1)
        for step in range(100):
            assert all(x + y == z for x, y, z in zip(s.stack, s.total, initial))
            if s.closed:
                break
            _, minimum, maximum, _ = b.bounds(s)
            choices = b.legal(s, (minimum, (minimum + maximum)//2))
            s = b.play(s, rng.choice(choices))
        else:
            pytest.fail("betting failed to terminate")
        net, rake = b.settle(s, tuple(range(n)), Fraction(1, 20), 10)
        assert sum(net) == -rake
        assert all(x + y >= 0 for x, y in zip(initial, net))


@pytest.mark.parametrize("name", ["river", "turn"])
def test_existing_postflop_reference(name):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "code" / "experiments"))
    import run_solver_benchmark as ref
    game = ref.load(name)
    flat = compile_game(from_open_spiel(game), constant_sum=0)
    q = quality(flat, flat.uniform(), zero_sum=True)
    tree = ref.Tree(game)
    expected = tree.evaluate([tree.uniform(0), tree.uniform(1)])
    assert q["exploitability"] == pytest.approx(expected["exploitability"], abs=1e-10)


def test_perturbation_bound(kuhn):
    import json
    import pyspiel
    spec = from_open_spiel(pyspiel.load_game("kuhn_poker"))
    changed = json.loads(json.dumps(spec))
    eps = .01
    rng = random.Random(81)
    for n in changed["nodes"]:
        if n["owner"] == -2:
            d = rng.uniform(-eps, eps)
            n["payoff"][0] += d
            n["payoff"][1] -= d
    other = compile_game(changed, constant_sum=0)
    a = quality(kuhn, kuhn.uniform(), zero_sum=True)["exploitability"]
    c = quality(other, other.uniform(), zero_sum=True)["exploitability"]
    assert abs(a-c) <= 2*eps + 1e-12


def test_outcome_estimator_exact_expectation(kuhn):
    from stage06.vr import sample_update, exact_baseline, OutcomeSolver
    g = kuhn
    policy = g.uniform()
    paths = []
    def visit(i, path):
        if g.owner[i] == -2:
            paths.append(path)
            return
        a, b = g.offsets[i:i+2]
        for j, child in enumerate(g.children[a:b]):
            visit(int(child), path + [j])
    visit(0, [])
    for p in range(2):
        oracle, expected = exact_baseline(g, policy, p)
        d, _, val = traverse(g, policy, p)
        for base in (np.zeros_like(oracle), oracle, oracle * .3 + .1):
            mean = np.zeros(g.nslots)
            ev = mass = 0
            for path in paths:
                delta, value, _, prob = sample_update(g, policy, p, None, base, forced=iter(path))
                mean += prob * delta
                ev += prob * value
                mass += prob
            assert mass == pytest.approx(1)
            np.testing.assert_allclose(mean, d, atol=1e-12, rtol=0)
            assert ev == pytest.approx(val, abs=1e-12)
        assert expected == pytest.approx(val)
    solver = OutcomeSolver(g, seed=44)
    for _ in range(300):
        solver.step()
    assert np.isfinite(solver.average()).all()


def test_array_backend_matches_cpu(kuhn):
    from stage06.array_backend import ArrayTraversal
    g = kuhn
    p = g.uniform()
    for dtype, tol in ((np.float64, 1e-12), (np.float32, 1e-6)):
        backend = ArrayTraversal(g, dtype=dtype)
        for player in range(2):
            d, r, v = backend.traverse(p, player)
            rd, rr, rv = traverse(g, p, player)
            np.testing.assert_allclose(d, rd, atol=tol, rtol=0)
            np.testing.assert_allclose(r, rr, atol=tol, rtol=0)
            assert v == pytest.approx(rv, abs=tol)


def test_cupy_if_available(kuhn):
    cp = pytest.importorskip("cupy")
    try:
        count = cp.cuda.runtime.getDeviceCount()
    except cp.cuda.runtime.CUDARuntimeError:
        pytest.skip("CUDA runtime unavailable")
    if not count:
        pytest.skip("CUDA device unavailable")
    from stage06.array_backend import ArrayTraversal
    backend = ArrayTraversal(kuhn, xp=cp)
    for p in range(2):
        d, r, v = backend.traverse(kuhn.uniform(), p)
        rd, rr, rv = traverse(kuhn, kuhn.uniform(), p)
        np.testing.assert_allclose(cp.asnumpy(d), rd, atol=1e-12, rtol=0)
        np.testing.assert_allclose(cp.asnumpy(r), rr, atol=1e-12, rtol=0)
        assert float(v) == pytest.approx(rv, abs=1e-12)


def test_expanded_grid_transfer():
    from stage06.abstraction import lift_single_raise
    from stage06.cpu import Solver
    ranges = [{parse("AsKs"): 1, parse("AhAd"): 1}, {parse("QcQd"): 1}]
    c = Checkdown(board=parse("2c7d9hJsTc"), samples=None)
    small = compile_game(build((1000, 1000), ranges, c, open_to=(250,), max_raises=1))
    large = compile_game(build((1000, 1000), ranges, c, open_to=(200, 250, 300), max_raises=1))
    solver = Solver(small)
    for _ in range(100):
        solver.step()
    p = solver.average()
    a = quality(small, p, zero_sum=True)
    z = quality(large, lift_single_raise(small, large, p), zero_sum=True)
    assert z["values"][0] == pytest.approx(a["values"][0], abs=1e-10)
    assert z["exploitability"] + 1e-9 >= a["exploitability"]


def test_river_continuation_and_counterfactual_values():
    from stage06.continuation import river_game, hand_values
    from stage06.metrics import evaluate
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "code" / "experiments"))
    import run_solver_benchmark as ref
    board = parse("2c7d9hJsQc")
    ranges = [{parse(h): 1 for h in ref.P1}, {parse(h): 1 for h in ref.P2}]
    g = compile_game(river_game(board, ranges), constant_sum=0)
    t = ref.Tree(ref.load("river"))
    q = quality(g, g.uniform(), zero_sum=True)
    assert q["exploitability"] == pytest.approx(t.evaluate([t.uniform(0), t.uniform(1)])["exploitability"], abs=1e-10)
    s = Solver(g)
    for _ in range(100):
        s.step()
    v = hand_values(g, s.average(), board, ranges)
    for p in range(2):
        assert all(x["compatible_mass"] > 0 for x in v[p].values())
        # Joint root values reconstruct from own weights times compatible opponent mass.
        weights = normalize_range(ranges[p], board)
        total = sum(weights[h]*x["compatible_mass"] for h, x in v[p].items())
        expected = sum(weights[h]*x["counterfactual"] for h, x in v[p].items()) / total
        assert expected == pytest.approx(evaluate(g, s.average())[p], abs=1e-12)


def test_entropy_proximal_step():
    from stage06.experiments import entropy_step
    p = np.array([.2, .3, .5])
    u = np.array([1., -2., .5])
    q = entropy_step(p, u, .7)
    kl = q @ np.log(q/p)
    assert (q-p) @ u >= kl/.7 - 1e-12


def test_icm_existing_reference():
    import icm_exact
    for stacks, prizes in (([50, 30, 20], [70, 30]), ([12, 8, 5, 3], [50, 30, 20])):
        np.testing.assert_allclose(icm(stacks, prizes), icm_exact.exact_icm(stacks, prizes), atol=1e-12, rtol=0)


@pytest.mark.parametrize("method", ["cfrplus", "dcfr", "bininary"])
def test_updates_against_python_reference(kuhn, method):
    g = kuhn
    native_solver = Solver(g, method)
    regrets = np.zeros(g.nslots)
    average = np.zeros(g.nslots)
    from stage06.cpu import regret_policy
    for t in range(12):
        for player in range(2):
            policy = regret_policy(g, regrets)
            delta, reach, _ = reference_update(g, policy, player)
            if method == "bininary":
                alpha, beta, gamma = bininary_factors(t)
            for i, p in enumerate(g.info_owner):
                if p != player:
                    continue
                a, b = g.info_offsets[i:i+2]
                old = regrets[a:b].copy()
                w = reach[i] * policy[a:b]
                if method == "cfrplus":
                    regrets[a:b] = np.maximum(0, old + delta[a:b])
                    average[a:b] += (t+1)*w
                elif method == "dcfr":
                    alpha = t**1.5 / (t**1.5+1)
                    regrets[a:b] = old*np.where(old >= 0, alpha, .5) + delta[a:b]
                    average[a:b] += (t+1)**2*w
                else:
                    regrets[a:b] = old*np.where(old >= 0, alpha, beta) + delta[a:b]
                    average[a:b] = gamma*average[a:b] + w
        native_solver.step()
        np.testing.assert_allclose(native_solver.regrets, regrets, atol=1e-11, rtol=0)
        np.testing.assert_allclose(native_solver.average_sum, average, atol=1e-10, rtol=0)
