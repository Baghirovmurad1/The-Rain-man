"""Cross-check vectorized best responses against the recursive reference."""
import numpy as np
import pytest

from stage06.layered_metrics import LayeredMetrics
from stage06.metrics import quality
from stage06.strategic_validation import make_game, RUNOUTS, solve


@pytest.mark.parametrize("expanded", [False, True])
def test_layered_matches_reference(expanded):
    g = make_game(RUNOUTS["train"], expanded)
    fast = LayeredMetrics(g)
    rng = np.random.default_rng(131)
    p = rng.random(g.nslots)
    p /= np.repeat(np.add.reduceat(p, g.info_offsets[:-1]), np.diff(g.info_offsets))
    for policy in (g.uniform(), p, solve(g, 12)):
        expected = quality(g, policy, zero_sum=True)
        actual = fast.quality(policy, zero_sum=True)
        for k in ("values", "best_responses", "deviation_gains", "nash_conv", "exploitability"):
            np.testing.assert_allclose(actual[k], expected[k], atol=1e-10, rtol=0)
