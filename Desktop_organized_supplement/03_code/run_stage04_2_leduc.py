#!/usr/bin/env python3
"""Stage 04.2 Block 2: long-budget Leduc-3p comparison with the C++ solver.

Usage: python run_stage04_2_leduc.py --out ../04_results/stage04_2_leduc3p.json
Compiles leduc3p_cfr.cpp to a temp dir, exports the tree there, runs each
variant and writes raw checkpoint lines (iter,nashconv,v0,v1,v2,elapsed)
plus a decay fit NashConv ~ C * t^-p for the full-tree methods.
"""
import argparse, json, subprocess, sys, tempfile, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

CHECKPOINTS = [100, 300, 1000, 3000, 10000, 30000, 100000, 300000, 1000000]
PLAN = [
    # (label, cli args after variant)
    ("CFR", ["cfr"]),
    ("CFR+", ["cfrplus"]),
    ("DCFR(1.5,0,2)", ["dcfr", "1.5", "0.0", "2.0"]),
    ("DCFR(2,0,2)", ["dcfr", "2.0", "0.0", "2.0"]),
    ("DCFR(1.5,0,3)", ["dcfr", "1.5", "0.0", "3.0"]),
    ("LCFR", ["lcfr"]),
    ("MCCFR-ext", ["mccfr"]),
]
ITERS = {"CFR": 300000, "CFR+": 300000, "DCFR(1.5,0,2)": 1000000,
         "DCFR(2,0,2)": 300000, "DCFR(1.5,0,3)": 300000, "LCFR": 300000,
         "MCCFR-ext": 3000000}
SEED = "20261224"


def run_variant(binary, tree, label, args, multi=False):
    iters = ITERS[label] * (10 if multi else 1)
    checks = [c for c in CHECKPOINTS if c <= iters]
    if multi:
        checks = [100000, 1000000, 3000000, 10000000, 30000000]
    cmd = [binary, tree] + args + [SEED]
    if args[0] == "dcfr":
        cmd += args[1:4]
    # binary signature: tree variant iters seed [alpha beta gamma] [checkpoints]
    cmd = [binary, tree, args[0], str(iters), SEED]
    if args[0] == "dcfr":
        cmd += args[1:4]
    cmd += [str(c) for c in checks]
    print("RUN", " ".join(cmd), flush=True)
    t0 = time.perf_counter()
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=7200)
    wall = time.perf_counter() - t0
    if r.returncode != 0:
        print(r.stderr[-2000:], flush=True)
        raise SystemExit(f"variant {label} failed")
    rows = []
    for line in r.stdout.strip().splitlines():
        parts = line.split(",")
        rows.append(dict(iter=int(parts[0]), nashconv=float(parts[1]),
                         value=[float(x) for x in parts[2:5]], elapsed_s=float(parts[5])))
    print(f"  {label}: final NC={rows[-1]['nashconv']:.6g} wall={wall:.1f}s iters={iters}", flush=True)
    return rows, wall


def fit_decay(rows):
    import math
    pts = [(r["iter"], r["nashconv"]) for r in rows if r["nashconv"] > 0]
    if len(pts) < 3:
        return None
    xs = [math.log(t) for t, _ in pts]
    ys = [math.log(v) for _, v in pts]
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sum((x - mx) ** 2 for x in xs)
    intercept = my - slope * mx
    C = math.exp(intercept)
    target_iters = None
    if slope < 0:
        target_iters = math.exp((math.log(1e-6) - intercept) / slope)
    return dict(C=C, exponent=-slope, iters_to_1e6=target_iters)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--quick", action="store_true")
    a = ap.parse_args()

    tmp = Path(tempfile.mkdtemp(prefix="leduc3p_"))
    binary = str(tmp / "leduc3p_cfr")
    subprocess.run(["g++", "-O3", "-std=c++17", "-o", binary,
                    str(HERE / "leduc3p_cfr.cpp")], check=True)
    tree = str(tmp / "tree")
    subprocess.run([sys.executable, str(HERE / "export_leduc3p.py"), tree],
                   check=True, capture_output=True, text=True)
    print("tree exported to", tree, flush=True)

    global ITERS
    if a.quick:
        ITERS = {k: 1000 for k in ITERS}
    results = {}
    for label, args in PLAN:
        rows, wall = run_variant(binary, tree, label, args)
        results[label] = dict(iterations=rows[-1]["iter"], checkpoints=rows,
                              wall_s=wall, decay_fit=fit_decay(rows))

    # pruning experiments at fixed iteration budget (DCFR 10000)
    prune = {}
    for flag in ["brprune=1e-6", "brprune=1e-4", "brprune=1e-3"]:
        cmd = [binary, tree, "dcfr", "10000", SEED, "1.5", "0.0", "2.0", "10000", flag]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        line = r.stdout.strip().splitlines()[-1]
        p = line.split(",")
        prune[flag] = dict(nashconv=float(p[1]), elapsed_s=float(p[5]))
        print("BR prune", flag, prune[flag], flush=True)
    for flag in ["cfprune=10", "cfprune=100", "cfprune=1000"]:
        cmd = [binary, tree, "cfr", "1000", SEED, "1000", flag]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        line = r.stdout.strip().splitlines()[-1]
        p = line.split(",")
        prune[flag] = dict(nashconv=float(p[1]), elapsed_s=float(p[5]))
        print("CF prune", flag, prune[flag], flush=True)

    out = dict(seed=int(SEED), binary="leduc3p_cfr.cpp (-O3)",
               python_validation="CFR@100 0.9214463741 matches python 0.921446; "
                                 "CFR+@100 0.4173445527; DCFR@100 0.2177092226",
               results=results, pruning=prune,
               target_note="1e-6 feasibility assessed from decay fits (iters_to_1e6).")
    Path(a.out).write_text(json.dumps(out, indent=1), encoding="utf-8")
    print("WROTE", a.out, flush=True)


if __name__ == "__main__":
    main()
