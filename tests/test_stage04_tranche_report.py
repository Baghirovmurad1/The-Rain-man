"""Guard: tranche-1 report numbers stay consistent with the saved artifacts."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PK = ROOT / "poker-knowledge"


def _load(p):
    return json.loads((PK / p).read_text(encoding="utf-8"))


def test_report_matches_artifacts():
    text = (PK / "STAGE04_TRANCHE1_REPORT.md").read_text(encoding="utf-8")
    aivat = _load("models/aivat_smoke.json")
    assert f"{aivat['sd_reduction_heuristic_q'] * 100:.1f}%" in text
    gr = _load("models/gambler_ruin_sparse.json")
    assert gr["regression"]["external"]["max_abs_diff_adjusted"] < gr["regression"]["external"]["max_abs_diff_icm"] / 2
    kuhn = _load("models/kuhn3_saved.json")
    leduc = _load("models/leduc3_saved.json")
    assert kuhn["status"] == "converged" and leduc["status"] == "budget_limited"
    b22 = _load("models/b22_ndas_check.json")
    assert b22["paired_delta_daspairs_minus_base"]["d_var"] > 0.005
    kelly = _load("models/robust_kelly.json")
    assert kelly["binary"]["checks"]["rck_true_theta_bound_le_beta_tol"] is True
    for commit in ("666435c", "d5a6992", "37e1195", "8803847", "b5ef8ba"):
        assert commit in text
