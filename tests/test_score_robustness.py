"""SCORE robustness: the rewritten core must reproduce the canonical rows of
card_counting_comparison.csv, and split/bootstrap variants must be finite
and deterministic. Pure numpy — runs in the smoke job."""
import csv
import json
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "Desktop_organized_supplement/03_code"))
sr = pytest.importorskip("score_robustness")

RAW = ROOT / "Desktop_organized_supplement/04_results/b22_raw/cnt_6d_s17_das_78.json"
CSV = ROOT / "Desktop_organized_supplement/04_results/card_counting_comparison.csv"


def _canonical_rows():
    d = json.loads(RAW.read_text(encoding="utf-8"))
    a = sr.arr(d)
    K = a.shape[0]
    out = {}
    for S, wong, label in sr.SPREADS:
        for m, nm in enumerate(d["systems"]):
            out[(label, nm)] = sr.evaluate(a[:, m], sr.folds_canonical(K), S, wong)
    return out


def test_canonical_replication_matches_published_csv():
    canon = _canonical_rows()
    rows = list(csv.DictReader(CSV.open(encoding="utf-8")))
    pub = {(r["spread"], r["system"]): r for r in rows
           if r["scenario"] == "6D S17 DAS NS" and r["penetration"] == "0.75"}
    for (label, nm), res in canon.items():
        r = pub[(label, nm)]
        assert res["score"] == pytest.approx(float(r["score_bet_only"]), abs=1e-6)
        assert res["ev"] == pytest.approx(float(r["ev_units_per_round"]), abs=1e-9)
        assert res["se_score"] == pytest.approx(float(r["se_score"]), abs=1e-6)
        assert res["n0"] == pytest.approx(float(r["n0_rounds"]), rel=1e-6)


def test_split_and_parameter_variants_stay_close():
    d = json.loads(RAW.read_text(encoding="utf-8"))
    a = sr.arr(d)
    K = a.shape[0]
    m = d["systems"].index("Hi-Lo")
    base = sr.evaluate(a[:, m], sr.folds_canonical(K), 12, False)
    for folds in (sr.folds_contiguous(K), sr.folds_random(K, 0), sr.folds_loo(K)):
        res = sr.evaluate(a[:, m], folds, 12, False)
        assert res["score"] is not None and np.isfinite(res["score"])
        assert abs(res["score"] - base["score"]) < 0.2  # split choice moves Hi-Lo SCORE by ~0.05
    for kw in (dict(window=1), dict(window=9), dict(clip=(1.0, 1.0))):
        res = sr.evaluate(a[:, m], sr.folds_canonical(K), 12, False, **kw)
        assert res["score"] == pytest.approx(base["score"], abs=1e-9)


def test_bootstrap_is_deterministic_and_brackets_point_estimate():
    d = json.loads(RAW.read_text(encoding="utf-8"))
    a = sr.arr(d)
    K = a.shape[0]
    m = d["systems"].index("Wong Halves")
    res = sr.evaluate(a[:, m], sr.folds_canonical(K), 12, False)
    s1 = sr.bootstrap_scores(res["contrib"], B=200, seed=7)
    s2 = sr.bootstrap_scores(res["contrib"], B=200, seed=7)
    assert np.array_equal(s1, s2)
    assert np.percentile(s1, 2.5) < res["score"] < np.percentile(s1, 97.5)
