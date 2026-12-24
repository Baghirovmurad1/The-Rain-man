"""Stage 04 tranche 1.2: sparse GR solver vs dense exact, ICM regression
adjustment and scaling conjecture (Diaconis-Ethier secs. 3-4)."""
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


sparse = _load("gambler_ruin_sparse", ROOT / "poker-knowledge/models/gambler_ruin_sparse.py")
dense = _load("gambler_ruin_dense", ROOT / "poker-knowledge/gambler_ruin_icm_check.py")


def test_sparse_matches_dense_exact():
    for caps in [(2, 2, 2), (1, 2, 5), (3, 5, 8), (1, 1, 10)]:
        sols = {sum(caps): sparse.solve_all_starts(sum(caps))}
        got = sparse.orders_at(sols, caps)
        want = dense.exact_elimination_orders(*caps)
        for o in want:
            assert abs(got[o] - want[o]) < 1e-10, (caps, o)


def test_scaling_conjecture_small():
    sols = {}
    for N in (6, 48):
        sols[N] = sparse.solve_all_starts(N)
    base = sparse.orders_at(sols, (1, 2, 3))
    scaled = sparse.orders_at(sols, (8, 16, 24))
    assert max(abs(scaled[o] - base[o]) for o in base) < 1e-3


def test_saved_regression_and_decay_meet_criteria():
    res = json.loads((ROOT / "poker-knowledge/models/gambler_ruin_sparse.json").read_text(encoding="utf-8"))
    for key in ("holdout", "external"):
        reg = res["regression"][key]
        # proposed criterion: adjustment at least halves max |GR-ICM| (reconstruction p.2.4)
        assert reg["max_abs_diff_adjusted"] < 0.5 * reg["max_abs_diff_icm"], (key, reg)
        assert reg["rmse_adjusted"] < 0.1 * reg["rmse_icm"], (key, reg)
    decay = {d["N"]: d["gr_times_N3"] for d in res["decay"]}
    assert abs(decay[200] - decay[60]) < 1e-3  # const/N^3 stabilised
    assert res["timings"]["200"]["states"] == 19701
