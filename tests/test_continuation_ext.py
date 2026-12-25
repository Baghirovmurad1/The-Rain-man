"""Шаг 7: независимая проверка результатов продолжения (шаги 2–6).

Пиннинг новых артефактов: воспроизводимость записанных значений, расширения
(бюджет 2x Leduc, C++ DP блэкджека, границы GR-погрешности, точный DP
просадки, репликация ICM-валидации)."""
import json
import math

import pytest

import blackjack2deck_dp as bj
import icm_exact as icm
import kelly_dependent as kd
from conftest import RESULTS


def _load(name):
    return json.loads((RESULTS / name).read_text(encoding="utf-8"))


# --------------------------------------------------------------------- шаг 2
def test_leduc3p_ext_crosschecks_recorded():
    rec = _load("leduc3p_cfr.json")
    ext = _load("leduc3p_cfr_ext.json")
    # чекпоинты увеличенных прогонов обязаны совпасть с базовыми бит-в-бит
    assert (ext["results"]["DCFR-2000"]["nashconv_checkpoints"]["1000"]
            == rec["results"]["DCFR"]["final_nashconv"])
    assert (ext["results"]["CFR+-1400"]["nashconv_checkpoints"]["700"]
            == rec["results"]["CFR+"]["final_nashconv"])
    assert (ext["mccfr_seeds"]["20261224"]["final_nashconv"]
            == rec["results"]["MCCFR-external"]["final_nashconv"])
    # лидерство DCFR при бюджете 2x
    assert ext["results"]["DCFR-2000"]["final_nashconv"] < \
        rec["results"]["DCFR"]["final_nashconv"]
    assert ext["results"]["DCFR-2000"]["final_nashconv"] < \
        ext["results"]["CFR+-1400"]["final_nashconv"]
    # разброс MCCFR по seed
    s = ext["mccfr_summary"]
    assert s["n_seeds"] == 4
    assert 0 < s["min_final_nashconv"] < s["max_final_nashconv"]
    assert s["sd_final_nashconv"] > 0.1


# --------------------------------------------------------------------- шаг 3
def test_blackjack_optimization_reproduces_recorded_evs():
    opt = _load("blackjack2deck_optimization.json")
    rec = _load("blackjack2deck_dp.json")
    rec_pk = _load("blackjack2deck_dp_peek.json")
    v = opt["verification"]
    assert v["no_peek"]["game_ev_recorded"] == rec["game_ev"]
    assert v["no_peek"]["game_ev_rerun"] == rec["game_ev"]
    assert v["peek"]["game_ev_recorded"] == rec_pk["game_ev"]
    assert v["peek"]["game_ev_rerun"] == rec_pk["game_ev"]
    assert v["no_peek"]["bitwise_equal"] and v["peek"]["bitwise_equal"]
    assert v["cpp_vs_python_states"]["all_equal"]
    m = opt["measurements"]["cpp_ext"]
    assert m["full_run_wall_s"]["speedup"] > 20
    assert opt["measurements"]["dealer_share_of_worker_time"]["dealer_share"] >= 0.95


def test_blackjack_cpp_extension_loaded_and_consistent():
    if not bj.EXT_LOADED:
        pytest.skip("blackjack_ext.so не собран")
    # быстрая сверка фолбэка и расширения на двух состояниях
    for up in (5, 9):
        code = bj.remove1(bj.full_code(2), up)
        assert bj.dealer_dist(code, up) == bj._dealer_dist_py(code, up)


# --------------------------------------------------------------------- шаг 4
def test_gr_forward_bound_contains_fraction_error():
    frac = icm.gr_icm_exact_fraction([5, 3, 2], [70, 30, 0])
    ref = icm.gr_icm([5, 3, 2], [70, 30, 0])
    bound = icm.gr_forward_error_bound([5, 3, 2], [70, 30, 0])
    for fb, f, r in zip(bound["forward_bound_start_per_player"], frac, ref):
        assert abs(float(f) - r) <= fb
        assert fb < 1e-10  # граница мала: решение точно для практики


def test_icm_gr_error_control_artifacts():
    d = _load("icm_gr_error_control.json")
    rep = d["recorded_reproduction"]
    assert rep["configs_all_bitwise_equal"] and rep["fraction_crosscheck_bitwise_equal"]
    for fc in d["fraction_crosschecks"]:
        assert fc["all_within_bounds"]
        assert fc["max_abs_float_minus_fraction"] <= max(fc["forward_bounds"])
    # полная система (50,30,20): 5151 состояние, граница конечна и мала
    big = [c for c in d["configs"] if c["n_states"] == 5151][0]
    assert all(b < 1e-9 for b in big["forward_bound_start_per_player"])
    assert big["max_abs_residual_after"] < 1e-10


# --------------------------------------------------------------------- шаг 5
def test_exact_markov_drawdown_matches_iid_and_shows_dependence():
    # rho=0 — iid-случай
    a = kd.exact_markov_drawdown(0.51, 0.0115, 500, 0.0)["p_min"]
    b = kd.exact_iid_drawdown(0.51, 0.0115, 500)["p_min"]
    assert abs(a - b) < 1e-12
    # зависимость увеличивает просадку
    d06 = kd.exact_markov_drawdown(0.51, 0.0115, 500, 0.6)["p_min"]
    assert d06 > 10 * a


def test_kelly_dependent_ext_drawdown_constrained():
    d = _load("kelly_dependent_ext.json")
    assert d["recorded_reproduction"]["all_bitwise_equal"]
    mc = d["exact_vs_recorded_mc"]
    assert mc["all_within_4se"] and mc["max_abs_z"] <= 4.0
    assert mc["rho0_vs_recorded_exact_iid_max_diff"] < 1e-12
    cr = d["dp_crosschecks"]
    assert cr["p_min_monotone_in_f"] and cr["worst_at_p_lo_and_rho_max"]
    cons = d["drawdown_constrained"]["constrained_by_rho_max"]
    f_iid = cons["rho_max=0.0"]["f"]
    f_dep = cons["rho_max=0.6"]["f"]
    assert 0 < f_dep < f_iid
    for v in cons.values():
        assert v["fine_grid_worst_p_min"] <= 0.05 + 1e-6
    # growth-робастная доля нарушает бюджет просадки при rho<=0.6
    ref = d["drawdown_constrained"]["reference_growth_robust"]
    assert ref["worst_p_min_rho_le_0_6"] > 0.10
    assert ref["f"] > f_dep


# --------------------------------------------------------------------- шаг 6
def test_icm_validation_ext_replication():
    d = _load("icm_validation_ext.json")
    assert d["recorded_reproduction"]["all_bitwise_equal"]
    b = d["binomial_analysis"]
    # ICM систематически не покрывает: покрытие далеко ниже номинала
    assert b["icm_pooled"]["coverage"] < 0.6
    assert b["icm_pooled"]["p_value_P_X_le_k"] < 1e-6
    # контроли в норме
    assert b["pl_control_pooled"]["coverage"] >= 0.8
    assert b["pl_control_pooled"]["p_value_P_X_le_k"] > 0.05
    assert b["gr_vs_exact_gr_pooled"]["k_covered"] == b["gr_vs_exact_gr_pooled"]["n_checks"]
    # контроль (5,5): модели тождественны и обе покрывают
    ctrl = [r for r in d["new_configs"] if r["stacks"] == [5, 5]][0]
    assert ctrl["models_coincide"]
    assert all(ctrl["gr_process_vs_icm"]["ci95_covers_prediction"])
    assert all(ctrl["pl_control_vs_icm"]["ci95_covers_prediction"])
    # направление смещения ICM: лидер занижен, аутсайдер завышен
    bias = d["bias_direction_3p"]
    assert bias["mean_z_leader"] > 1.0
    assert bias["mean_z_outsider"] < -1.0


def test_knowledge_base_extended_cards_present():
    """Шаг 7: новые карточки E05–E09 проходят схему и дедупликацию."""
    import json as _json
    from conftest import KB
    cards = [_json.loads(x) for x in
             (KB / "knowledge.jsonl").read_text(encoding="utf-8").splitlines()
             if x.strip()]
    ids = [c["id"] for c in cards]
    assert len(ids) == len(set(ids))
    new = [c for c in cards if c["id"] in {"E05", "E06", "E07", "E08", "E09"}]
    assert len(new) == 5
    required = {"id", "claim", "status", "block", "metric", "unit", "source",
                "version", "check", "limitations", "assumptions", "topic",
                "corpus_lines", "source_type", "depends_on"}
    for c in new:
        assert required <= set(c), (c["id"], required - set(c))
        assert c["status"] == "проверено расчётом"
        assert c["block"] == "16"
    # дедупликация: утверждения новых карточек не дублируют E01–E04
    old_claims = " ".join(c["claim"] for c in cards if c["id"][:1] == "E"
                          and c["id"] not in {"E05", "E06", "E07", "E08", "E09"})
    for c in new:
        assert c["claim"][:40] not in old_claims
