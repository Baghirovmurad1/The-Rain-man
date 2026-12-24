"""Шаг 3: точный DP двухколодного блэкджека (2D H17 DAS)."""
import pytest

import blackjack2deck_dp as bj


@pytest.mark.parametrize("up", range(10))
def test_dealer_distribution_sums_to_one(up):
    code = bj.remove1(bj.full_code(2), up)
    d = bj.dealer_dist(code, up)
    assert sum(d) == pytest.approx(1.0, abs=1e-12)
    assert all(x >= 0 for x in d)


def test_dealer_bust_probability_vs_six():
    d = bj.dealer_dist(bj.remove1(bj.full_code(2), 5), 5)
    assert d[6] == pytest.approx(0.4388, abs=1e-3)  # bust vs 6


def test_dealer_blackjack_probability_vs_ace():
    d = bj.dealer_dist(bj.remove1(bj.full_code(2), 0), 0)
    assert d[0] == pytest.approx(0.3107, abs=1e-3)  # BJ при тузе наверху


@pytest.mark.parametrize("i1,i2,up,expected", [
    (9, 6, 9, -0.4622),   # 17 vs T (stand)
    (9, 9, 9, 0.4443),    # 20 vs T (stand)
    (7, 7, 9, -0.5637),   # 8,8 vs T (split)
    (0, 7, 5, 0.4640),    # A,8 vs 6 (stand)
])
def test_spot_evs_match_exact_dp(i1, i2, up, expected):
    assert bj.initial_hand_ev(i1, i2, up, 2) == pytest.approx(expected, abs=0.01)


def test_cpp_ext_bitwise_matches_python_reference():
    """Шаг 3 (продолжение): C++ хот-путь дилера обязан бит-в-бит совпадать
    с Python-эталоном; без собранного .so тест пропускается (фолбэк активен)."""
    if not bj.EXT_LOADED:
        pytest.skip("blackjack_ext.so не собран (build_blackjack_ext.sh)")
    states = [(bj.remove1(bj.full_code(2), up), up) for up in range(10)]
    for (i1, i2, up) in [(0, 9, 5), (7, 7, 9), (9, 5, 0), (0, 0, 0), (9, 9, 9)]:
        code = bj.full_code(2)
        for idx in (i1, i2, up):
            code = bj.remove1(code, idx)
        states.append((code, up))
    for code, up in states:
        assert bj.dealer_dist(code, up) == bj._dealer_dist_py(code, up)


def test_hard16_vs_ten_is_bad():
    ev = bj.initial_hand_ev(9, 5, 9, 2)  # жёсткие 16 против T
    assert -0.62 < ev < -0.47


def _initial_actions(i1, i2, up, peek=False):
    code = bj.full_code(2)
    for idx in (i1, i2, up):
        code = bj.remove1(code, idx)
    low = bj.LOW[i1] + bj.LOW[i2]
    aces = (i1 == 0) + (i2 == 0)
    pair = i1 if i1 == i2 else -1
    return bj._hand_actions(code, up, low, aces, True, pair, 3 if pair >= 0 else 0, peek)


@pytest.mark.parametrize("i1,i2,up,expected", [
    (9, 9, 5, "stand"),    # T,T против 6
    (7, 7, 9, "hit"),      # 8,8 против T в no-peek постановке DP; в peek-играх (США) — split
    (4, 4, 5, "double"),   # 5,5 против 6: удвоение, не сплит
    (0, 7, 9, "stand"),    # A,8 против T
    (0, 1, 5, "double"),   # A,2 против 6
])
def test_basic_strategy_spot_checks(i1, i2, up, expected):
    acts = _initial_actions(i1, i2, up)
    assert max(acts, key=acts.get) == expected

