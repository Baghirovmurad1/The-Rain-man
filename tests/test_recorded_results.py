"""Шаг 1: записанные артефакты результатов не расходятся с кодом/утверждениями."""
import json
from collections import defaultdict

import pytest

import icm_exact as icm
from conftest import RESULTS


def _load(name):
    return json.loads((RESULTS / name).read_text(encoding="utf-8"))


def test_solver_benchmark_recorded_shape():
    b = _load("solver_benchmark.json")
    assert len(b["runs"]) == 182
    assert b["pokerkit"]["mismatches"] == 0
    assert b["pokerkit"]["showdowns"] == 1530


def test_poker_experiments_icm_block_matches_exact_icm():
    d = _load("poker_experiments_supplement.json")
    block = d["icm"]
    assert icm.exact_icm(block["stacks"], block["payouts"]) == pytest.approx(block["icm"], abs=1e-9)
    after = icm.icm_allin_equity(block["stacks"], block["payouts"], 0, 1, 20)
    assert after == pytest.approx(block["after"], abs=1e-9)
    assert icm.required_win_prob(block["stacks"], block["payouts"], 0, 1, 20) == \
        pytest.approx(block["required_win_prob_p1"], abs=1e-9)


def test_three_player_kuhn_nashconv_decreases_with_iterations():
    d = _load("poker_experiments_supplement.json")
    rows = {r["iterations"]: r for r in d["three_player_kuhn"] if r["method"] == "CFR"}
    assert rows[1000]["nash_conv"] < rows[100]["nash_conv"]


def test_river_rake_rows_conserve_money():
    d = _load("poker_experiments_supplement.json")
    for r in d["river_rake"]:
        assert r["ev_p1"] + r["ev_p2"] + r["house"] == pytest.approx(0.0, abs=1e-4)


def test_card_counting_wong_halves_never_loses_to_hilo_on_score():
    rows = _load("card_counting_comparison_raw.json")
    assert len(rows) == 150
    g = defaultdict(dict)
    for r in rows:
        g[(r["scenario"], r["penetration"], r["spread"])][r["system"]] = r
    pairs = [v for v in g.values() if "Wong Halves" in v and "Hi-Lo" in v]
    greater = sum(1 for v in pairs
                  if v["Wong Halves"]["score_bet_only"] > v["Hi-Lo"]["score_bet_only"])
    equal = sum(1 for v in pairs
                if v["Wong Halves"]["score_bet_only"] == v["Hi-Lo"]["score_bet_only"])
    less = sum(1 for v in pairs
               if v["Wong Halves"]["score_bet_only"] < v["Hi-Lo"]["score_bet_only"])
    assert (greater, equal, less) == (20, 5, 0)


def test_kelly_sensitivity_recorded_rck_values():
    k = _load("kelly_sensitivity.json")
    assert k["seed"] == 20261223
    exp3 = k["experiment3_fractions"]
    assert exp3["rck"]["f"] == pytest.approx(0.046378, abs=1e-4)
    assert exp3["cvxpy"]["rck_cvxpy"] == pytest.approx(exp3["rck"]["f"], abs=1e-4)
    assert exp3["cvxpy"]["drk_box_cvxpy"] > 0
