"""Stage 04 tranche 1.3: 3-player Kuhn/Leduc saved strategies, verify-from-file."""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
pytest.importorskip("pyspiel")

spec = importlib.util.spec_from_file_location(
    "multiplayer_saved", ROOT / "poker-knowledge/models/multiplayer_saved.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def _probs_sum_to_one(saved):
    for v in saved["strategy"].values():
        assert abs(sum(pr for _, pr in v) - 1.0) < 1e-9


def test_kuhn3_generate_verify_roundtrip(tmp_path):
    out = tmp_path / "kuhn3_small.json"
    saved = mod.generate(str(out), "kuhn_poker", 3, 2000, "cfrplus")
    assert saved["num_information_states"] == 48
    _probs_sum_to_one(saved)
    gains = saved["per_player_best_response_gain"]
    assert all(g >= -1e-12 for g in gains.values())
    assert abs(sum(gains.values()) - saved["nash_conv"]) < 1e-9
    diffs = mod.verify(str(out))
    assert diffs["nash_conv_abs_diff"] < 1e-9
    assert diffs["max_gain_abs_diff"] < 1e-9


def test_saved_kuhn3_converged_and_saved_leduc3_budget_limited():
    kuhn = json.loads((ROOT / "poker-knowledge/models/kuhn3_saved.json").read_text(encoding="utf-8"))
    assert kuhn["status"] == "converged" and kuhn["nash_conv"] <= 1e-6
    assert kuhn["num_information_states"] == 48
    _probs_sum_to_one(kuhn)
    assert abs(sum(kuhn["per_player_best_response_gain"].values()) - kuhn["nash_conv"]) < 1e-9

    leduc = json.loads((ROOT / "poker-knowledge/models/leduc3_saved.json").read_text(encoding="utf-8"))
    # honest record: convergence criterion NOT met at this compute budget
    assert leduc["status"] == "budget_limited"
    assert leduc["num_information_states"] == 25800
    assert leduc["nash_conv"] > 0.1
    assert leduc["per_player_best_response_gain"] is None
    _probs_sum_to_one(leduc)
