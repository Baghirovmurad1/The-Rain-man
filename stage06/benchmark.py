"""Process-isolated lifecycle benchmark. Run with python -m stage06.benchmark."""
import argparse
import json
import os
import platform
import resource
import statistics
import subprocess
import sys
import tempfile
import time
from importlib import metadata
from pathlib import Path
import numpy as np
from .game import compile_game
from .cpu import Solver, native
from .metrics import quality
from .tasks import task
from .vr import OutcomeSolver

TASKS = ("kuhn", "leduc", "river", "turn", "hu", "six_chip", "six_icm")


def worker(name, method, iterations, seed):
    start = time.perf_counter()
    spec = task(name)
    built = time.perf_counter()
    g = compile_game(spec)
    compiled = time.perf_counter()
    if method != "vr":
        native()
    ready = time.perf_counter()
    solver = OutcomeSolver(g, seed=seed) if method == "vr" else Solver(g, method)
    train_seconds = eval_seconds = 0.0
    rows = []
    checkpoints = sorted({1, min(10, iterations), iterations})
    zero_sum = g.players == 2 and name != "six_icm"
    for t in range(1, iterations+1):
        t0 = time.perf_counter()
        solver.step()
        train_seconds += time.perf_counter() - t0
        if t in checkpoints:
            t0 = time.perf_counter()
            avg = quality(g, solver.average(), zero_sum=zero_sum)
            current = None if method == "vr" else quality(g, solver.current(), zero_sum=zero_sum)
            eval_seconds += time.perf_counter() - t0
            rows.append({"iteration": t, "train_s": train_seconds, "evaluation_s": eval_seconds,
                         "elapsed_s": time.perf_counter()-start, "average": avg, "current": current})
    return {"task": name, "method": method, "seed": seed, "spec_sha256": g.sha256,
            "nodes": len(g.owner), "infosets": len(g.keys), "slots": g.nslots,
            "build_s": built-start, "compile_s": compiled-built, "native_init_s": ready-compiled,
            "peak_rss_kib_linux": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            "rows": rows}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--games", nargs="+", choices=TASKS, default=["kuhn", "leduc", "river", "hu", "six_chip", "six_icm"])
    p.add_argument("--methods", nargs="+", choices=["cfrplus", "dcfr", "bininary", "vr"],
                   default=["cfrplus", "dcfr", "bininary"])
    p.add_argument("--iterations", type=int, default=30)
    p.add_argument("--repeats", type=int, default=2)
    p.add_argument("--output", type=Path, default=Path("stage06/data/benchmark.json"))
    p.add_argument("--cache", choices=["cold", "warm"], default="cold")
    p.add_argument("--worker", nargs=4, help=argparse.SUPPRESS)
    a = p.parse_args()
    if a.worker:
        name, method, it, seed = a.worker
        print(json.dumps(worker(name, method, int(it), int(seed))))
        return
    if a.iterations < 1 or a.repeats < 1:
        p.error("positive iterations and repeats required")
    rows = []
    for name in a.games:
        for method in a.methods:
            for rep in range(a.repeats):
                # Each run gets an empty native cache and a fresh process.
                with tempfile.TemporaryDirectory(prefix="rainman-bench-") as tmp:
                    env = dict(os.environ, TMPDIR=tmp, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1")
                    prep = 0.0
                    if a.cache == "warm" and method != "vr":
                        t0 = time.perf_counter()
                        subprocess.run([sys.executable, "-c", "from stage06.cpu import native; native()"],
                                       env=env, capture_output=True, check=True)
                        prep = time.perf_counter() - t0
                    start = time.perf_counter()
                    proc = subprocess.run([sys.executable, "-m", "stage06.benchmark", "--worker",
                                           name, method, str(a.iterations), str(20261227+rep)],
                                          env=env, capture_output=True, text=True)
                    if proc.returncode:
                        raise RuntimeError(f"{name}/{method} failed: {proc.stderr}")
                    row = json.loads(proc.stdout)
                    row["process_wall_s"] = time.perf_counter()-start
                    row["repeat"] = rep
                    row["native_cache"] = a.cache
                    row["native_preparation_s"] = prep
                    rows.append(row)
                    a.output.parent.mkdir(parents=True, exist_ok=True)
                    a.output.with_suffix(".partial.json").write_text(json.dumps(rows, indent=2) + "\n")
                    print(f"{name} {method} repeat {rep+1}/{a.repeats}", file=sys.stderr, flush=True)
    thresholds = [1.0, .1, .02]
    summary = []
    for name in a.games:
        for method in a.methods:
            runs = [r for r in rows if r["task"] == name and r["method"] == method]
            for threshold in thresholds:
                hits = []
                for r in runs:
                    for step in r["rows"]:
                        q = step["average"]
                        error = q.get("exploitability", q["nash_conv"])
                        if error <= threshold:
                            hits.append(step["elapsed_s"])
                            break
                interval = None
                if hits:
                    samples = np.random.default_rng(20261227).choice(hits, size=(10000, len(hits)))
                    interval = np.quantile(np.median(samples, axis=1), [.025, .975]).tolist()
                summary.append({"task": name, "method": method, "threshold": threshold,
                                "reached": len(hits), "runs": len(runs),
                                "median_elapsed_s": statistics.median(hits) if hits else None,
                                "range_elapsed_s": [min(hits), max(hits)] if hits else None,
                                "bootstrap_median_ci95_conditional_on_hit": interval})
    versions = {}
    for package in ("numpy", "open_spiel", "pokerkit"):
        try:
            versions[package] = metadata.version(package)
        except metadata.PackageNotFoundError:
            versions[package] = None
    result = {"schema": "rainman.benchmark/1", "python": platform.python_version(),
              "platform": platform.platform(), "machine": platform.machine(), "versions": versions,
              "threshold_metric": "exploitability for zero-sum HU; NashConv for multiway",
              "threshold_units": "task payoff units", "checkpoints": "first observed checkpoint",
              "iterations": a.iterations, "repeats": a.repeats, "native_cache": a.cache,
              "vram_peak_bytes": None, "runs": rows, "summary": summary}
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    a.output.with_suffix(".partial.json").unlink(missing_ok=True)
    print(a.output)


if __name__ == "__main__":
    main()
