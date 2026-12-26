"""Independent checks using the immutable rows from 04B, 05.3 and 05.4."""
import csv
import json
import math
import shutil
import subprocess
import sys

import numpy as np
import pytest

from stage05.generate_checksums import GROUPS, MANIFEST, ROOT, fingerprint


def load(relative):
    return json.loads((ROOT / relative).read_text(encoding="utf-8"))


@pytest.mark.parametrize("fault", ["corrupt", "remove", "drop_entry", "stale_engine", "stale_rule"])
def test_manifest_rejects_damage_without_repair(tmp_path, fault):
    for folder, names in GROUPS.values():
        for name in names:
            dest = tmp_path / folder / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / folder / name, dest)
    manifest = tmp_path / MANIFEST
    shutil.copyfile(ROOT / MANIFEST, manifest)
    target = tmp_path / "stage05/data/exp05_4_ccs_mccfr.json"
    if fault == "remove":
        target.unlink()
    elif fault == "corrupt":
        target.write_bytes(b"!" + target.read_bytes()[1:])
    elif fault == "drop_entry":
        snapshot = json.loads(manifest.read_bytes())
        del snapshot["result_files"][target.name]
        manifest.write_text(json.dumps(snapshot))
    else:
        key = "engine_manifest.json" if fault == "stale_engine" else "rule_manifest.json"
        target = tmp_path / "stage04b/data" / key
        inner = json.loads(target.read_bytes())
        if fault == "stale_engine":
            inner["production"]["sha256"] = "0" * 64
        else:
            inner["built_from"]["production_sha256"] = "0" * 64
        target.write_text(json.dumps(inner))
        # Even a deliberately regenerated outer checksum must not hide stale provenance.
        snapshot = json.loads(manifest.read_bytes())
        group = "related_files_sha256"
        snapshot[group][target.relative_to(tmp_path).as_posix()] = fingerprint(target, group)
        manifest.write_text(json.dumps(snapshot))
    before = manifest.read_bytes()
    run = subprocess.run([sys.executable, tmp_path / "stage05/verify_reproducibility.py", "--checksums-only"],
                         cwd=tmp_path, capture_output=True, text=True)
    assert run.returncode != 0 and str(target) in run.stderr, run.stderr
    assert manifest.read_bytes() == before


@pytest.mark.parametrize("boxes", [1, 2])
def test_pooled_settlement_contrasts(boxes):
    name = f"fix_b{boxes}"
    expected = load("stage04b/data/analysis_fix.json")[name]
    with (ROOT / f"stage04b/data/paired_{name}_batches.csv").open(newline="") as f:
        rows = list(csv.DictReader(f))
    assert [int(r["batch"]) for r in rows] == list(range(200))
    assert expected["meta"]["boxes"] == boxes
    ev = {}
    for arm in "AHBECD":
        stakes = sum(int(r[arm + "_stakes"]) for r in rows)
        assert stakes == boxes * sum(int(r[arm + "_rounds"]) for r in rows)
        ev[arm] = 100 * math.fsum(float(r[arm + "_net"]) for r in rows) / stakes
    pairs = {"peek": "HA", "timing": "BH", "settlement": "EB", "adaptation_enhc": "CB",
             "adaptation_obo": "DE", "full_matched_policy": "CA", "joint": "DC"}
    assert set(pairs) == set(expected["contrasts"])
    for metric, (a, b) in pairs.items():
        point = expected["contrasts"][metric]["point"]
        assert abs(ev[a] - ev[b] - point) < 1e-12, (name, metric)


@pytest.mark.parametrize("game,n", [("kuhn", 20), ("leduc", 12)])
def test_paired_mccfr_bootstrap(game, n):
    saved = load("stage05/data/exp05_4_ccs_mccfr.json")["games"][game]
    checkpoints = ([1000, 3000] if game == "kuhn" else [2000]) + [10000, 30000, 100000]
    assert saved["checkpoints"] == checkpoints
    assert [r["iterations"] for r in saved["summary"]] == checkpoints
    assert len(saved["rows"]) == n * len(checkpoints)
    seeds = {}
    for summary in saved["summary"]:
        rows = [r for r in saved["rows"] if r["iterations"] == summary["iterations"]]
        assert len(rows) == summary["reps"] == n
        assert {r["rep"] for r in rows} == set(range(n))
        for row in rows:
            assert seeds.setdefault(row["rep"], row["seed"]) == row["seed"]
            assert row["seed"] == 20261225 + 1000 * row["rep"] + (500000 if game == "leduc" else 0)
        assert len(set(seeds.values())) == n
        a = np.array([r["standard_exploitability"] for r in rows])
        b = np.array([r["ccs_exploitability"] for r in rows])
        delta = a - b
        np.testing.assert_allclose(delta, [r["difference"] for r in rows], rtol=0, atol=1e-15)
        samples = np.random.default_rng(12345).choice(delta, size=(10000, n))
        lo, hi = np.quantile(samples.mean(axis=1), [0.025, 0.975])
        assert summary["ccs_better_count"] == int(sum(delta > 0))
        assert summary["ci_excludes_zero"] == bool(lo > 0 or hi < 0)
        assert summary["ci_strictly_positive"] == bool(lo > 0)
        for key, value in {"standard_mean": a.mean(), "ccs_mean": b.mean(),
                           "mean_paired_difference": delta.mean(), "ci95_lo": lo, "ci95_hi": hi,
                           "mean_reduction_percent": (100 * delta / a).mean(),
                           "median_reduction_percent": np.median(100 * delta / a)}.items():
            assert abs(summary[key] - value) < 1e-12, (game, summary["iterations"], key)


@pytest.mark.parametrize("street,percent", [("turn", 63.79), ("flop", 37.61)])
def test_equity_summary(street, percent):
    spot = load("stage05/data/exp05_3_equity_rqmc.json")["spots"][street]
    rows = [r for r in spot["rows"] if r["n"] == 4096]
    assert all(r["k"] == 32 and r["budget"] == 4096 * 32 for r in rows)
    rmse = {r["method"]: r["rmse"] for r in rows}
    assert len(rmse) == len(rows) == 5
    assert rmse["mc_pcg64"] == spot["mc_rmse_at_n_max"]
    assert round(100 * (1 - rmse["sobol_scrambled"] / rmse["mc_pcg64"]), 2) == percent


def test_local_claim_metrics():
    data = load("results/poker_experiments_supplement.json")
    kuhn = [r for r in data["three_player_kuhn"] if r["players"] == 3 and r["iterations"] == 10000]
    assert {r["method"]: round(r["value"][2], 4) for r in kuhn} == {"CFR": .0497, "CFR+": .0473}
    assert {r["method"]: float(f"{r['nash_conv']:.2g}") for r in kuhn} == {"CFR": 3.6e-4, "CFR+": 7.9e-7}
    assert [round(r["full_game_exploitability"], 3) for r in data["action_abstraction"]["rows"]] == [.103, .123]
    assert round(data["icm"]["required_win_prob_p1"] * 100, 2) == 53.13
    rake = {r["rake"]: r for r in data["river_rake"]}
    assert round(rake[0]["ev_p1"], 4) == .0588 and round(rake[.05]["ev_p1"], 4) == -.0187
    for row in rake.values():
        assert abs(row["house"] + row["ev_p1"] + row["ev_p2"]) < 1e-12
    safe = data["safe_exploitation"]["rows"][0]
    assert safe["epsilon"] == 0 and round(safe["ev_vs_model"], 3) == .309
    assert round(safe["worst_case"], 3) == .059
