"""Kelly exact DP vs Monte Carlo, and the lower(0, n) NaN guard."""
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "Desktop_organized_supplement/03_code"))
kelly = pytest.importorskip("kelly_supplement")


def test_lower_guard():
    assert kelly.lower(0, 400) == 0.0
    assert kelly.lower(400, 400) == pytest.approx(0.05 ** (1 / 400))  # CP lower for w=n: alpha^(1/n), not 1.0
    assert 0.0 < kelly.lower(220, 400) < 0.55


def test_exact_vs_monte_carlo():
    p, f, h = 0.51, 0.02, 500
    exact_pmin = kelly.exact(p, f, h)["p_min"]
    rng = np.random.default_rng(0)
    n_paths, chunk = 20000, 2000
    hits = 0
    u, d = np.log1p(f), np.log1p(-f)
    for _ in range(n_paths // chunk):
        wins = (rng.random((chunk, h)) < p)
        logw = np.cumsum(np.where(wins, u, d), axis=1)
        hits += int((logw.min(axis=1) < np.log(0.5) - 1e-12).sum())
    mc = hits / n_paths
    se = (mc * (1 - mc) / n_paths) ** 0.5
    assert abs(mc - exact_pmin) < 5 * se + 1e-12
