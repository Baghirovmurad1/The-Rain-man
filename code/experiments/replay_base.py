"""Compare fresh calculations with immutable baseline artifacts, including schemas."""
import argparse
import csv
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
STORED = ROOT / "results" / "baseline"
FILES = dict(blackjack="blackjack.json", poker="poker.json", river="river.json",
             counts="counts.json count_bins.csv", pair="pair.json", shoe="shoe.json",
             trace="first_difference.json", sensitivity="sensitivity.json",
             indices="indices.csv", risk="risk.json", regress="regress.json",
             validate="comparison.json barrier.json")


def diff(a, b):
    """Structural equality plus absolute tolerance on numeric leaves. Reject NaNs."""
    if isinstance(a, (dict, list)) or isinstance(b, (dict, list)):
        if type(a) is not type(b) or len(a) != len(b):
            raise ValueError("structure or length changed")
        if isinstance(a, dict):
            if a.keys() != b.keys():
                raise ValueError("keys changed")
            pairs = ((a[k], b[k]) for k in a)
        else:
            pairs = zip(a, b, strict=True)
        count, largest = 0, 0.
        for x, y in pairs:
            n, d = diff(x, y)
            count += n
            largest = max(largest, d)
        return count, largest
    if type(a) != type(b):
        raise ValueError("value type changed")
    if a is None or isinstance(a, bool):
        if a != b:
            raise ValueError("logical value changed")
        return 1, 0.
    try:
        x, y = float(a), float(b)
    except ValueError:
        if a != b:
            raise ValueError("text changed")
        return 1, 0.
    if not math.isfinite(x) or not math.isfinite(y):
        raise ValueError("nonfinite value")
    return 1, abs(x-y)


def compare(p, q):
    if p.suffix == '.json':
        n, d = diff(json.loads(p.read_text()), json.loads(q.read_text()))
    else:
        n, d = 0, 0.
        with p.open(newline='') as a, q.open(newline='') as b:
            for x, y in zip(csv.reader(a), csv.reader(b), strict=True):
                count, delta = diff(x, y)
                n += count
                d = max(d, delta)
    if not n or d > 1e-9:
        raise ValueError(f'{p.name}: {n} leaves, maximum difference {d}')
    return dict(file=p.name, compared=n, max_abs_diff=d)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, help="Write a new comparison report")
    opt = parser.parse_args()
    env = dict(os.environ, PYTHONUTF8='1', PYTHONDONTWRITEBYTECODE='1',
               OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1', MKL_NUM_THREADS='1')
    rows = []
    with tempfile.TemporaryDirectory(prefix='replay_') as tmp:
        target = Path(tmp)
        code = target / 'code' / 'baseline'
        dest = target / 'results' / 'baseline'
        shutil.copytree(ROOT / 'code' / 'baseline', code)
        dest.mkdir(parents=True)
        # validate.controls also checks the archived benchmark count. Never compare
        # this input against itself or count it as a recalculated output.
        shutil.copyfile(STORED/'bench.json', dest/'bench.json')
        for name, expected in FILES.items():
            t = time.perf_counter()
            run = subprocess.run([sys.executable, str(code / (name+'.py'))],
                                 cwd=target, capture_output=True, text=True, env=env, timeout=900)
            row = dict(script=name, seconds=round(time.perf_counter()-t, 4), files=[])
            try:
                if run.returncode:
                    raise RuntimeError(run.stderr[-1200:])
                row['files'] = [compare(STORED/f, dest/f) for f in expected.split()]
            except (OSError, RuntimeError, ValueError) as err:
                row['error'] = str(err)
            print(json.dumps(row, ensure_ascii=False), flush=True)
            rows.append(row)
    if opt.output:
        with opt.output.open('x', encoding='utf8') as f:
            json.dump(dict(python=sys.version.split()[0], results=rows), f, indent=2, ensure_ascii=False)
    return int(any('error' in row for row in rows))


if __name__ == '__main__':
    sys.exit(main())
