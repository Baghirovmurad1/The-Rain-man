"""Шаг 2: Leduc-3p и сходимость CFR-вариантов (короткие прогоны)."""
import pytest

import leduc3p_cfr as L


@pytest.fixture(scope="module")
def tree():
    return L.build_leduc_3p()


def test_all_terminals_zero_sum(tree):
    terms = [tree.payoff[i] for i, k in enumerate(tree.kind) if k == 2]
    assert terms and all(abs(sum(x)) < 1e-9 for x in terms)


def test_root_chance_probabilities_sum_to_one(tree):
    assert sum(tree.probs[tree.root]) == pytest.approx(1.0, abs=1e-12)


def test_uniform_profile_value_is_zero_sum(tree):
    val = L.evaluate_profile(tree, L.uniform_profile(tree))
    assert sum(val) == pytest.approx(0.0, abs=1e-9)


def test_uniform_profile_is_far_from_equilibrium(tree):
    nc = L.nashconv(tree, L.uniform_profile(tree))
    assert nc > 5.0


@pytest.mark.parametrize("variant,iters", [
    ("cfr", 40),
    ("cfrplus", 12),
    ("dcfr", 25),
    ("lcfr", 25),
])
def test_full_cfr_variants_reduce_nashconv(tree, variant, iters):
    prof, _ = L.run_full_cfr(tree, variant, iters)
    nc = L.nashconv(tree, prof)
    assert 0.0 <= nc < 5.0
    assert sum(L.evaluate_profile(tree, prof)) == pytest.approx(0.0, abs=1e-9)


def test_mccfr_external_reduces_nashconv(tree):
    prof, _ = L.run_mccfr_external(tree, 400, seed=20261224)
    nc = L.nashconv(tree, prof)
    assert 0.0 <= nc < 10.57988522376543
    # AIVAT (Block 5): with a scaled exact heuristic the estimator's sd must
    # be below the raw payoff sd on the same trajectories (fixed seed).
    import random

    import aivat_experiment as A

    eng = A.Aivat(tree)
    u = eng.make_u("scaled", 0.5)
    itab, ctab = eng.correction_tables(u)
    rng = random.Random(20261224)
    raw, aiv = [], []
    for _ in range(3000):
        tr = eng.sample_trajectory(rng)
        e = eng.estimate(*tr, itab, ctab, u)
        raw.append(e["raw"]); aiv.append(e["aivat"])
    import statistics

    assert statistics.pstdev(aiv) < statistics.pstdev(raw)
    assert abs(statistics.fmean(aiv) - eng.true_value) < 0.35

