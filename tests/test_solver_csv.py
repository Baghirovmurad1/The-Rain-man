"""Solver benchmark CSV rebuilt from saved JSON: LP present, wall_seconds present,
exploitability == NashConv/2. Runs without pyspiel (rebuild path only)."""
import csv
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "Desktop_organized_supplement/04_results"
SCRIPT = ROOT / "Desktop_organized_supplement/03_code/run_solver_benchmark.py"


def test_rebuild_csv_from_json(tmp_path):
    shutil.copy(RESULTS / "solver_benchmark.json", tmp_path / "solver_benchmark.json")
    subprocess.run([sys.executable, str(SCRIPT), "--out", str(tmp_path), "--rebuild-csv"],
                   check=True, capture_output=True, text=True)
    rows = list(csv.DictReader(open(tmp_path / "solver_benchmark.csv")))
    assert rows and "wall_seconds" in rows[0] and "train_seconds" in rows[0]
    lp = [r for r in rows if r["method"] == "lp"]
    assert len(lp) == 4  # kuhn, leduc, river, turn — LP no longer dropped from CSV
    assert {r["game"] for r in lp} == {"kuhn", "leduc", "river", "turn"}
    for r in rows:
        if r["nash_conv"]:
            assert float(r["exploitability"]) == pytest.approx(float(r["nash_conv"]) / 2, rel=1e-12)
    tex = [r for r in rows if r["method"].startswith("texassolver") and r["iterations"] == "101"]
    assert tex and all(float(r["wall_seconds"]) > float(r["train_seconds"]) for r in tex)
