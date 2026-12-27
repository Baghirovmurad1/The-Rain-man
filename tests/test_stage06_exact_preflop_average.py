"""Check exact preflop averaging and unchanged sampled regret trajectories."""
import numpy as np

from stage06.exact_preflop_average import ExactPreflopAverageHU
from stage06.metrics import reference_update
from stage06.sampled_hu import Entry, SampledHU
from test_stage06_sampled_hu import fixture


def test_exact_average_matches_own_reach():
    ranges, boards, game = fixture()
    solver = ExactPreflopAverageHU(ranges, boards, seed=31)
    rng = np.random.default_rng(75)
    raw = rng.uniform(.1, 2, game.nslots)
    policy = raw / np.repeat(np.add.reduceat(raw, game.info_offsets[:-1]), np.diff(game.info_offsets))
    for i, key in enumerate(game.keys):
        a, b = game.info_offsets[i:i+2]
        solver.entries[key] = Entry(game.actions[i], raw[a:b].tolist(), [0.] * (b-a))
    for p in (0, 1):
        _, reach, _ = reference_update(game, policy, p)
        solver.average_preflop(p)
        for i, key in enumerate(game.keys):
            if key[0] != p or "board:" in key[1]:
                continue
            a, b = game.info_offsets[i:i+2]
            np.testing.assert_allclose(solver.preflop_sum[key], reach[i]*policy[a:b], atol=1e-12)
    solver.clear_caches()


def test_exact_average_preserves_regret_samples():
    ranges, boards, _ = fixture()
    sampled = SampledHU(ranges, boards, seed=16)
    exact = ExactPreflopAverageHU(ranges, boards, seed=16)
    for _ in range(200):
        sampled.step()
        exact.step()
    assert sampled.entries.keys() == exact.entries.keys()
    for key in sampled.entries:
        np.testing.assert_array_equal(sampled.entries[key].regrets, exact.entries[key].regrets)
    sampled.clear_caches()
