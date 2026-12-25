"""Stage 04 tranche 1.4: B22 NDAS paired rerun (engine-level, smoke shoes)."""
import importlib.util
import json
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "b22_ndas_check", ROOT / "poker-knowledge/models/b22_ndas_check.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


@pytest.mark.skipif(shutil.which("g++") is None, reason="g++ required for b22_engine")
def test_ndas_daspairs_raise_variance_toward_woo():
    res = mod.run(shoes=800, seed=21)
    base, pairs = res["base_ndas"], res["ndas_daspairs"]
    # direction of the B22 gap: DAS pair table under NDAS rules raises var/cov
    assert pairs["var_box"] > base["var_box"]
    assert pairs["cov_boxes"] > base["cov_boxes"]
    assert res["paired_delta_daspairs_minus_base"]["d_var"] > 0.003


def test_saved_b22_replicates_gap_and_closes_it():
    res = json.loads((ROOT / "poker-knowledge/models/b22_ndas_check.json").read_text(encoding="utf-8"))
    d = res["deltas_vs_woo_ndas"]
    # base NDAS published-table run sits below WoO var by >> its jackknife SE
    assert d["base_ndas"]["d_var"] < -0.005
    assert abs(d["base_ndas"]["d_var"]) > 3 * res["base_ndas"]["se_var"]
    # DAS-pairs variant lands within ~2 SE of WoO moments at this budget
    assert abs(d["ndas_daspairs"]["d_var"]) < 2.5 * res["ndas_daspairs"]["se_var"] + 0.001
    assert abs(d["ndas_daspairs"]["d_cov"]) < 2.5 * res["ndas_daspairs"]["se_cov"] + 0.001
    # DAS control row matches the WoO DAS moments
    assert abs(res["das_control"]["var_box"] - res["woo_das"]["var"]) < 0.005
