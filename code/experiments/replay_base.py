#!/usr/bin/env python3
"""Re-run the baseline computations in an isolated directory and compare with stored results.

    python3 code/experiments/replay_base.py            # verify stored results
    python3 code/experiments/replay_base.py --update   # refresh results/replay_base.json

The stored measurements under results/baseline/ are read-only.
"""
import argparse
import csv
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CODE = ROOT / "code" / "baseline"
STORED = ROOT / "results" / "baseline"
REPORT = ROOT / "results" / "replay_base.json"
SCRIPTS = "blackjack poker river counts pair shoe sensitivity indices risk regress validate".split()
TIMEKEY = re.compile(r"ms|time|sec|memory|rss|peak|version|platform", "I")


def flat(x, p=""):
    if isinstance(x, dict):
        return {k: v for a, b in x.items() for k, v in flat(b, f"{p}/{a}").items()}
    if isinstance(x, list):
        return {k: v for a, b in enumerate(x) for k, v in flat(b, f"{p}/{a}").items()}
    return {p: x}


def load(p):
    return flat(json.load(open(p, encoding="utf-8")) if p.endswith("json")
                else list(csv.reader(open(p, encoding="utf-8"))))


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--update", action="store_true")
    a = ap.parse_args()
    T = Path(tempfile.mkdtemp(prefix="baseline_replay_"))
    (T / "results").mkdir()
    for f in CODE.glob("*.py"):
        shutil.copy(f, T / f.name)
    old = {p.name: p for p in STORED.iterdir() if p.suffix in (".json", ".csv")}
    rows = []
    for n in SCRIPTS:
        t = time.time()
        r = subprocess.run([sys.executable, "-W", "ignore", str(T / f"{n}.py")],
                           cwd=T, capture_output=True, text=True,
                           env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1",
                                "PYTHONUTF8": "1", "OPENBLAS_NUM_THREADS": "1"},
                           timeout=900)
        e = dict(script=n + ".py", exit=r.returncode,
                 seconds=round(time.time() - t, 1),
                 error=r.stderr.strip().splitlines()[-1] if r.returncode else None,
                 files=[])
        for q in sorted((T / "results").iterdir()):
            if q.stat().st_mtime < t - 0.01 or q.name not in old:
                continue
            x0, y0 = load(old[q.name]), load(q)
            keys = [k for k in x0 if k in y0 and not TIMEKEY.search(k)]
            diffs = []
            for k in keys:
                u, v = num(x0[k]), num(y0[k])
                if u is not None and v is not None:
                    diffs.append((abs(u - v), k))
                elif x0[k] != y0[k]:
                    diffs.append((math.inf, k))
            worst = max(diffs, default=(0, ""))
            e["files"].append(dict(file=q.name, compared=len(keys),
                                   only_old=len(set(x0) - set(y0)),
                                   only_new=len(set(y0) - set(x0)),
                                   max_abs_diff=str(worst[0]) if math.isinf(worst[0]) else worst[0],
                                   where=worst[1],
                                   n_diff_over_1e_9=sum(d > 1e-9 for d, _ in diffs)))
        rows.append(e)
        print(json.dumps(e, ensure_ascii=False), flush=True)
    shutil.rmtree(T, ignore_errors=True)
    bad = [r for r in rows if r["exit"] or any(f["n_diff_over_1e_9"] for f in r["files"])]
    if a.update:
        REPORT.write_text(json.dumps(dict(date=time.strftime("%Y-%m-%d"),
                                          python=sys.version.split()[0], results=rows),
                                     ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"Replay: {len(rows)} scripts, {len(bad)} with deviations")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
