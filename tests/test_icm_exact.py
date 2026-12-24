"""Шаги 4/6: точный ICM и точный GR-ICM с контролем погрешности."""
from fractions import Fraction

import pytest

import icm_exact as icm

STACKS = [50, 30, 20]
PAYOUTS = [70, 30]


def test_exact_icm_known_triple():
    eq = icm.exact_icm(STACKS, PAYOUTS)
    assert eq == pytest.approx([45.17857142857143, 32.25, 22.57142857142857], abs=1e-12)


def test_exact_icm_fractions():
    fr = icm.exact_icm_fractions(STACKS, PAYOUTS)
    assert fr == [Fraction(1265, 28), Fraction(129, 4), Fraction(158, 7)]


def test_exact_icm_sums_to_payout_pool():
    assert sum(icm.exact_icm(STACKS, PAYOUTS)) == pytest.approx(100.0, abs=1e-12)
    assert sum(icm.exact_icm([4, 3, 2, 1], [50, 30, 20, 0])) == pytest.approx(100.0, abs=1e-12)
    # Gilbert (2009) satellite counterexample, exact fractions: B and C gain
    # from a chip-fair three-way bet, uninvolved D loses (see gilbert_search.py)
    import gilbert_search as gs

    res = gs.verify_gilbert_counterexample()
    assert res["initial_float"] == pytest.approx([0.9952, 0.5256, 0.5256, 0.9536], abs=5e-5)
    assert res["after_float"] == pytest.approx([0.9914, 0.5316, 0.5316, 0.9455], abs=5e-5)
    assert res["participant_gains"] == [1, 2] and res["bystander_loses"]
    # two-player fair bets: both participants lose ICM equity, bystander gains
    delta, _, _ = gs.fair_bet_delta([50, 30, 20], [70, 30, 0], 0, 1, 20)
    assert delta[0] < 0 and delta[1] < 0 and delta[2] > 0


def test_exact_icm_symmetric_equal_stacks():
    eq = icm.exact_icm([10, 10, 10], [60, 30, 10])
    assert eq == pytest.approx([100 / 3] * 3, abs=1e-12)


def test_allin_equity_known():
    eq = icm.icm_allin_equity(STACKS, PAYOUTS, 0, 1, 20)
    assert eq == pytest.approx([44.41666666666667, 29.964285714285715, 25.61904761904762], abs=1e-9)


def test_allin_changes_sum_zero():
    before = icm.exact_icm(STACKS, PAYOUTS)
    after = icm.icm_allin_equity(STACKS, PAYOUTS, 0, 1, 20)
    assert sum(a - b for a, b in zip(after, before)) == pytest.approx(0.0, abs=1e-9)


def test_required_win_prob_known():
    p = icm.required_win_prob(STACKS, PAYOUTS, 0, 1, 20)
    assert p == pytest.approx(0.5313111545988258, abs=1e-12)


def test_required_win_prob_even_heads_up():
    # 2 игрока, равные стеки: ICM совпадает с фишками, нужно ровно 50%
    p = icm.required_win_prob([50, 50], [100, 0], 0, 1, 20)
    assert p == pytest.approx(0.5, abs=1e-12)


def test_gr_symmetric_stacks():
    eq = icm.gr_icm([2, 2, 2], [70, 30, 0])
    assert eq == pytest.approx([100 / 3] * 3, abs=1e-9)


def test_gr_first_place_proportional_to_stacks():
    p = icm.gr_first_place([5, 3, 2])
    assert p == pytest.approx([0.5, 0.3, 0.2], abs=1e-9)


def test_gr_two_players_equals_icm():
    gr = icm.gr_icm([5, 3], [70, 30])
    exact = icm.exact_icm([5, 3], [70, 30])
    assert gr == pytest.approx(exact, abs=1e-9)


def test_gr_deviates_from_icm_on_three_players():
    gr = icm.gr_icm([5, 3, 2], [70, 30, 0])
    exact = icm.exact_icm([5, 3, 2], [70, 30, 0])
    assert gr[0] > exact[0] + 0.1      # лидеру GR даёт больше, чем ICM
    assert gr[2] < exact[2] - 0.1      # аутсайдеру — меньше
    assert max(abs(a - b) for a, b in zip(gr, exact)) > 0.5


def test_gr_numerical_residuals_are_tiny():
    rep = icm.gr_icm_error_report([5, 3, 2], [70, 30, 0])
    assert rep["max_abs_residual_after"] < 1e-10
    assert rep["refinement_correction"] < 1e-10


def test_gr_fraction_matches_float_on_small_case():
    exact = icm.gr_icm_exact_fraction([3, 2, 1], [10, 5, 0])
    fl = icm.gr_icm([3, 2, 1], [10, 5, 0])
    assert [float(x) for x in exact] == pytest.approx(fl, abs=1e-9)
    assert sum(exact) == Fraction(15)


def test_gr_large_stacks_solve_converges_and_sums():
    eq = icm.gr_icm([50, 30, 20], [70, 30, 0])
    assert sum(eq) == pytest.approx(100.0, abs=1e-6)
    assert all(x >= 0 for x in eq)


def test_gr_boundary_and_permutation_invariants():
    # single player takes first place in both models
    assert icm.gr_icm([5], [70, 30, 0]) == pytest.approx([70.0], abs=1e-9)
    assert icm.exact_icm([5], [70, 30, 0]) == pytest.approx([70.0], abs=1e-12)
    # zero stack: ICM assigns the last place; GR transition is undefined -> guard
    assert icm.exact_icm([10, 0], [70, 30]) == pytest.approx([70.0, 30.0], abs=1e-12)
    with pytest.raises(ValueError):
        icm.gr_icm([3, 0], [10, 0])
    # permutation invariance of GR equities (Stage 04.2 Block 4)
    base = icm.gr_icm([5, 3, 2], [70, 30, 0])
    perm = [2, 0, 1]
    vals = icm.gr_icm([[5, 3, 2][i] for i in perm], [70, 30, 0])
    assert vals == pytest.approx([base[i] for i in perm], abs=1e-9)
    # unit scaling: GR(50,30,20) vs GR(5,3,2) differ by < 0.002 (fast convergence)
    fine = icm.gr_icm([50, 30, 20], [70, 30, 0])
    assert max(abs(a - b) for a, b in zip(fine, base)) < 0.002
