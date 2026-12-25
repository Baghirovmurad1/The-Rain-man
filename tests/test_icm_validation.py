"""Шаг 6: симуляция GR-процесса против точных предсказаний ICM и GR."""
import numpy as np
import pytest

import icm_exact as icm
import icm_validation as val


def test_gr_simulation_matches_exact_gr_within_sampling_error():
    stacks, payouts = [5, 3, 2], [70, 30, 0]
    place, pmat, steps = val.simulate_gr(stacks, payouts, 8000, seed=123)
    exact_gr = np.array(icm.gr_icm(stacks, payouts))
    emp = pmat.mean(axis=0)
    se = pmat.std(axis=0, ddof=1) / np.sqrt(len(pmat))
    assert np.all(np.abs(emp - exact_gr) <= 4.0 * se + 1e-12)
    assert steps > 0


def test_plackett_luce_control_matches_icm():
    stacks, payouts = [5, 3, 2], [70, 30, 0]
    place, pmat, _ = val.simulate_plackett_luce(stacks, payouts, 8000, seed=321)
    exact = np.array(icm.exact_icm(stacks, payouts))
    emp = pmat.mean(axis=0)
    se = pmat.std(axis=0, ddof=1) / np.sqrt(len(pmat))
    assert np.all(np.abs(emp - exact) <= 4.0 * se + 1e-12)


def test_simulation_deterministic_under_seed():
    p1, _, _ = val.simulate_gr([3, 2, 1], [10, 5, 0], 200, seed=99)
    p2, _, _ = val.simulate_gr([3, 2, 1], [10, 5, 0], 200, seed=99)
    assert np.array_equal(p1, p2)
    # каждый турнир: места — перестановка 1..n
    assert all(sorted(row) == [1, 2, 3] for row in p1[:50])
