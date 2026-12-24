"""Tree (own exact evaluator) vs OpenSpiel on Kuhn. Skipped without pyspiel;
CI has a dedicated job with open_spiel installed."""
import sys
from pathlib import Path

import pytest

pyspiel = pytest.importorskip("pyspiel")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "Desktop_organized_supplement/03_code"))
rb = pytest.importorskip("run_solver_benchmark")


def test_tree_lp_and_cfrplus_match_openspiel():
    g = rb.load("kuhn")
    T = rb.Tree(g)
    lp_value = T.lp()
    assert lp_value == pytest.approx(-1 / 18, abs=1e-9)
    # OpenSpiel CFR+ long run converges to the same value on Kuhn.
    s = pyspiel.CFRPlusSolver(g)
    for _ in range(20000):
        s.evaluate_and_update_policy()
    v = pyspiel.expected_returns(g.new_initial_state(), s.average_policy(), -1, True)[0]
    assert v == pytest.approx(lp_value, abs=1e-6)
    # Own evaluator: CFR+ average policy extracted through Tree is near-optimal.
    pol = T.from_policy(s.average_policy())
    ev = T.evaluate(pol)
    assert ev["value"] == pytest.approx(lp_value, abs=1e-6)
    assert ev["exploitability"] < 1e-6
