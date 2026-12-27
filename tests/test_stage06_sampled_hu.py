"""External sampling agrees with exact counterfactual updates on a tiny game."""
import numpy as np
import pytest

from stage06.cards import parse
from stage06.game import CHANCE, TERMINAL, compile_game
from stage06.layered_metrics import LayeredMetrics
from stage06.metrics import probabilities, reference_update
from stage06.preflop import build
from stage06.sampled_hu import Entry, SampledHU, regret_probs
from stage06.strategic import StrategicHU


def fixture():
    ranges = [{parse("AsKs"): 1, parse("AhAd"): 1}, {parse("QcQd"): 1}]
    boards = [parse("2c3d4h5s6c"), parse("Qh9h8c7d2s")]
    game = compile_game(build((100, 100), ranges,
                              StrategicHU(boards, big_blind=10, pot_fractions=("1/2", "1")),
                              small_blind=5, big_blind=10, open_to=(25,), max_raises=1),
                        constant_sum=0)
    return ranges, boards, game


def exact_average_increment(g, policy, traverser):
    out = np.zeros(g.nslots)
    def visit(i, reach):
        owner = g.owner[i]
        if owner == TERMINAL:
            return
        a, b = g.offsets[i:i+2]
        probs = probabilities(g, policy, i)
        if owner == traverser:
            for c in g.children[a:b]:
                visit(int(c), reach)
        else:
            if owner != CHANCE:
                out[g.slots[a:b]] += reach * probs
            for c, w in zip(g.children[a:b], probs):
                visit(int(c), reach * w)
    visit(0, 1.0)
    return out


@pytest.mark.parametrize("player", [0, 1])
def test_sampled_update_mean_matches_exact(player):
    ranges, boards, g = fixture()
    solver = SampledHU(ranges, boards, seed=391 + player)
    rng = np.random.default_rng(781)
    regrets = rng.uniform(.1, 2, g.nslots)
    policy = regrets / np.repeat(np.add.reduceat(regrets, g.info_offsets[:-1]),
                                 np.diff(g.info_offsets))
    for i, key in enumerate(g.keys):
        a, b = g.info_offsets[i:i+2]
        solver.entries[key] = Entry(g.actions[i], regrets[a:b].tolist(), [0.] * (b-a))
    expected, _, value = reference_update(g, policy, player)
    expected_avg = exact_average_increment(g, policy, player)
    slot = {key: (int(g.info_offsets[i]), int(g.info_offsets[i+1]))
            for i, key in enumerate(g.keys)}
    # Enumerate the chance distribution and opponent actions using the same
    # public transitions as the sampler. This avoids rare-event MC tolerances.
    got = np.zeros((2, g.nslots))
    total_value = 0.
    from stage06.sampled_hu import regret_probs
    for deal_index, hands in enumerate(solver.hands):
        compatible = solver.compatible[deal_index]
        for board_index in compatible:
            board = solver.boards[board_index]
            chance = solver.deal_weights[deal_index] / len(compatible)

            def visit(state, street, raises, hist, reach):
                owner = state.turn
                actions = solver.actions(state, street, raises)
                key, entry = solver.entry(owner, hands[owner], hist, actions)
                probs = regret_probs(entry.regrets)
                a, b = slot[key]
                def child(action, w):
                    nxt, st, nr, terminal, reveal = solver.transition(state, street, raises, action)
                    if terminal:
                        return solver.payoff(nxt, hands, board, player)
                    h = hist + (solver.label(action),)
                    if reveal:
                        h += (solver.reveal(board, st),)
                    return visit(nxt, st, nr, h, w)
                if owner == player:
                    values = [child(action, reach) for action in actions]
                    v = sum(w*x for w, x in zip(probs, values))
                    got[0, a:b] += reach * (np.asarray(values) - v)
                    return v
                got[1, a:b] += reach * np.asarray(probs)
                return sum(w * child(action, reach*w) for action, w in zip(actions, probs))

            total_value += chance * visit(solver.root, 0, 0, (), chance)
    np.testing.assert_allclose(got[0], expected, atol=1e-10, rtol=0)
    np.testing.assert_allclose(got[1], expected_avg, atol=1e-10, rtol=0)
    assert total_value == pytest.approx(value, abs=1e-10)
    solver.clear_caches()


def test_sampled_solver_improves_exact_quality():
    ranges, boards, g = fixture()
    solver = SampledHU(ranges, boards, seed=13)
    metric = LayeredMetrics(g)
    before = metric.quality(g.uniform(), zero_sum=True)["exploitability"]
    for _ in range(5000):
        solver.step()
    after = metric.quality(solver.policy_for(g), zero_sum=True)["exploitability"]
    assert after < before / 10
    solver.clear_caches()


def test_deal_sampler_matches_compatible_distribution():
    ranges, boards, _ = fixture()
    solver = SampledHU(ranges, boards, seed=123)
    counts = {}
    for _ in range(10000):
        hands, board = solver.sample_deal()
        assert len(set(hands[0] + hands[1] + board)) == 9
        counts[hands, board] = counts.get((hands, board), 0) + 1
    for i, hands in enumerate(solver.hands):
        for j in solver.compatible[i]:
            expected = solver.deal_weights[i] / len(solver.compatible[i])
            assert abs(counts.get((hands, solver.boards[j]), 0)/10000 - expected) < .03
    solver.clear_caches()
