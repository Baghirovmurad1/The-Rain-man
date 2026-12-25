"""Шаг 5: робастный Келли при зависимых исходах."""
import math

import numpy as np
import pytest

import kelly_dependent as kd


def test_joint2_marginals_consistent():
    for rho in (0.0, 0.3, 0.7):
        p11, p10, p00 = kd.joint2(0.55, rho)
        assert p11 + p10 + p00 == pytest.approx(1.0, abs=1e-9)
        assert p11 + p10 / 2 == pytest.approx(0.55, abs=1e-9)  # маргиналь


def test_joint2_independence_at_zero_rho():
    p11, _, _ = kd.joint2(0.6, 0.0)
    assert p11 == pytest.approx(0.36, abs=1e-12)


def test_joint2_p11_nondecreasing_in_rho():
    vals = [kd.joint2(0.55, r)[0] for r in (0.0, 0.25, 0.5, 0.75)]
    assert vals == sorted(vals)


def test_growth_zero_at_zero_fraction():
    assert kd.growth_block2(0.0, 0.55, 0.5) == 0.0


def test_growth_decreases_with_positive_correlation():
    g0 = kd.growth_block2(0.05, 0.55, 0.0)
    g5 = kd.growth_block2(0.05, 0.55, 0.5)
    assert g5 < g0


def test_plugin_fraction_matches_grid_argmax():
    f = kd.plugin_fraction_block2(0.55, 0.0)
    grid = np.linspace(0.001, 0.4, 400)
    vals = [kd.growth_block2(x, 0.55, 0.0) for x in grid]
    assert f == pytest.approx(float(grid[int(np.argmax(vals))]), abs=0.01)


def test_robust_fraction_beats_plugin_in_worst_case():
    rob = kd.robust_fraction_gauss(0.50, 0.57, 0.5)
    f_plug = kd.plugin_fraction_block2(0.55, 0.0)
    p_grid = np.linspace(0.50, 0.57, 5)
    rho_grid = np.linspace(0.0, 0.5, 4)
    worst_rob = min(kd.growth_block2(rob["f"], p, r) for p in p_grid for r in rho_grid)
    worst_plug = min(kd.growth_block2(f_plug, p, r) for p in p_grid for r in rho_grid)
    assert worst_rob >= worst_plug - 1e-12
    assert rob["f"] <= f_plug + 1e-9


def test_rck_fraction_below_full_kelly():
    f_rck = kd.rck_fraction_iid(0.55, 0.5, 0.1)
    assert 0 < f_rck < 2 * 0.55 - 1
    # Block 6 extensions: large KL ambiguity kills the bet; CVaR cap binds mildly
    import kelly_robust2 as kr

    assert kr.kl_dro_fraction(eps=0.05)["f"] == 0.0
    assert kr.kl_dro_fraction(eps=0.001)["f"] > 0.03
    cv = kr.cvar_constrained(cvar_cap=0.02)
    assert 0 < cv["f"] < 0.05 and cv["worst_cvar"] <= 0.02 + 1e-9


def test_hypergeometric_growth_and_robust_ordering():
    assert kd.growth_hyper(0.0, 104, 54, 6) == 0.0
    rob = kd.robust_fraction_hyper(104, 48, 58, 6)
    assert 0 < rob["f"] < 1.0 / 6


def test_markov_sequence_stationary_frequency_and_drawdown_ordering():
    rng = np.random.default_rng(7)
    W = kd.markov_wins(rng, 4000, 500, 0.51, 0.6)
    assert float(W.mean()) == pytest.approx(0.51, abs=0.01)
    sim = kd.simulate_rules(W, {"plug": 0.02, "half": 0.01})
    # при той же маргинали рост на ставку одинаков по p; проверяем знак роста
    assert sim["plug"]["growth_per_bet"] > 0
    # точный iid DP: чем больше доля, тем выше P(min<0.5)
    e1 = kd.exact_iid_drawdown(0.51, 0.02, 500)
    e2 = kd.exact_iid_drawdown(0.51, 0.04, 500)
    assert e2["p_min"] > e1["p_min"]
