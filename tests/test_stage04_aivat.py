"""Stage 04 tranche 1.1: AIVAT correction terms on Kuhn poker.

Criteria (STAGES_04_10_RECONSTRUCTION.md p.2.4): unbiasedness vs the exact
value (|bias| within a few SE), variance not above the raw estimator under
an imprecise Qhat, and exact-Q telescoping to a constant.
"""
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MOD = ROOT / "poker-knowledge/models/aivat_smoke.py"
spec = importlib.util.spec_from_file_location("aivat_smoke", MOD)
aivat = importlib.util.module_from_spec(spec)
spec.loader.exec_module(aivat)


def test_exact_q_telescopes_and_estimators_unbiased():
    res = aivat.run(samples=30_000, seed=7)
    est = res["estimators"]
    # exact-Q correction is constant at the true value (float noise only)
    assert est["corrected_exact_q"]["sd"] < 1e-9
    assert abs(est["corrected_exact_q"]["mean"] - res["true_value_player0"]) < 1e-9
    # every estimator unbiased within 4 SE at this seed
    for name in ("raw", "corrected_heuristic_q", "imaginary_base"):
        assert abs(est[name]["z_bias"]) < 4.0, (name, est[name])


def test_heuristic_q_reduces_variance():
    res = aivat.run(samples=30_000, seed=7)
    est = res["estimators"]
    assert est["corrected_heuristic_q"]["sd"] < 0.5 * est["raw"]["sd"]
    assert est["imaginary_base"]["sd"] < est["raw"]["sd"]
    assert res["sd_reduction_heuristic_q"] > 0.5


def test_saved_result_file_matches_criteria():
    saved = json.loads((ROOT / "poker-knowledge/models/aivat_smoke.json").read_text(encoding="utf-8"))
    est = saved["estimators"]
    assert saved["samples"] == 200_000
    assert est["corrected_exact_q"]["sd"] < 1e-9
    assert abs(est["corrected_heuristic_q"]["z_bias"]) < 3.0
    assert saved["sd_reduction_heuristic_q"] > 0.8
