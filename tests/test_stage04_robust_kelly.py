"""Stage 04 tranche 1.5: generalised risk-constrained (Busseti-Ryu-Boyd) Kelly."""
import importlib.util
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


rk = _load("robust_kelly", ROOT / "poker-knowledge/models/robust_kelly.py")


def test_binary_case_matches_existing_desktop_rck():
    desk = _load("kelly_supplement", ROOT / "Desktop_organized_supplement/03_code/kelly_supplement.py")
    ours, lam, binding = rk.risk_constrained_fraction([1.0, -1.0], [0.55, 0.45], 0.5, 0.1)
    theirs, lam2 = desk.rck(0.55, 0.5, 0.1)
    assert binding and abs(ours - theirs) < 1e-6
    assert abs(lam - lam2) < 1e-12
    assert abs(rk.moment(ours, [1.0, -1.0], [0.55, 0.45], lam) - 1.0) < 1e-9


def test_kelly_and_theta_properties():
    assert abs(rk.kelly_fraction([1.0, -1.0], [0.51, 0.49]) - 0.02) < 1e-9
    th = rk.theta_bound(0.02, [1.0, -1.0], [0.51, 0.49], 0.5)
    assert abs(th["theta"] - 1.0) < 1e-6 and abs(th["bound"] - 0.5) < 1e-6  # Kelly optimality -> theta=1
    # negative-growth rule at the evaluation distribution: no nontrivial bound
    assert rk.theta_bound(0.1, [1.0, -1.0], [0.51, 0.49], 0.5)["bound"] == 1.0


def test_saved_experiment_checks():
    res = json.loads((ROOT / "poker-knowledge/models/robust_kelly.json").read_text(encoding="utf-8"))
    b = res["binary"]
    ck = b["checks"]
    assert ck["rck_true_ruin_within_beta_3se"] and ck["rck_low_ruin_within_beta_3se"]
    assert ck["full_est_ruin_violates_beta"]
    # documented subtlety: oracle half-Kelly grows slightly more at horizon 1000
    # but is moment-infeasible for (alpha,beta)=(0.5,0.1); RCK beats every
    # moment-feasible fractional rule and its theta bound equals beta
    assert ck["half_true_moment_infeasible"] and ck["half_true_theta_bound_gt_beta"]
    assert ck["rck_true_growth_ge_max_feasible_fractional"]
    assert ck["rck_true_theta_bound_le_beta_tol"]
    m = res["multi"]
    assert m["moment_at_rck"] <= 1.0 + 1e-9
    assert m["fractions"]["rck"] < m["fractions"]["full"]
