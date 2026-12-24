#!/usr/bin/env python3
"""Run all baseline computations in a fresh sibling directory.

    python3 code/baseline/run_all.py

Published measurements in results/baseline/ are never overwritten.
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CODE = ROOT / "code" / "baseline"
SCRIPTS = ("blackjack poker river bench counts pair shoe trace sensitivity "
           "indices risk regress validate").split()


def main():
    out = Path(tempfile.mkdtemp(prefix="baseline_run_", dir=ROOT.parent))
    scripts = out / "code" / "baseline"
    scripts.mkdir(parents=True)
    for f in CODE.glob("*.py"):
        if f.name != "run_all.py":
            (scripts / f.name).write_bytes(f.read_bytes())
    (out / "results").mkdir()
    env = {**os.environ, "PYTHONUTF8": "1", "OPENBLAS_NUM_THREADS": "1",
           "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1", "NUMEXPR_NUM_THREADS": "1"}
    for name in SCRIPTS:
        print("Running", name, flush=True)
        with (out / f"{name}.log").open("w", encoding="utf-8") as log:
            subprocess.run([sys.executable, str(scripts / f"{name}.py")],
                           check=True, cwd=out, stdout=log, stderr=subprocess.STDOUT, env=env)
    print("Outputs:", out, flush=True)


if __name__ == "__main__":
    main()
