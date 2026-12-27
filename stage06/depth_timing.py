"""End-to-end CPU timing on the same small 100 bb HU control game."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import time

import numpy as np

from .cpu import Solver, native
from .depth_study import depth_config, study_config
from .error_separation import make_game, quality, ranges
from .layered_metrics import LayeredMetrics
from .sampled_hu import SampledHU
from .strategic_study import atomic_json, seed_for

THRESHOLDS = (10.0, 3.0, 1.0, 0.1)
CHECKPOINTS = {"cfr_plus": (1, 10, 50, 100, 250, 500),
               "mccfr": (100, 500, 2000, 10000, 30000)}


def first_hits(rows, thresholds=THRESHOLDS):
    return {str(t): next(({"iterations": r["iterations"],
                          "elapsed_s": r["elapsed_s"], "exploitability": r["exploitability"]}
                         for r in rows if r["exploitability"] <= t), None) for t in thresholds}


def worker(method):
    if method not in CHECKPOINTS:
        raise ValueError("unknown method")
    study = study_config()
    stack = depth_config(study, 100)["stacks"]
    boards = study["base"]["training_boards"][0]
    seed = seed_for(study["base"]["seed"], "depth_timing", 0)
    start = time.perf_counter()
    process_start = float(os.environ.get("RAINMAN_TIMING_START", start))
    phases = {}
    if method == "cfr_plus":
        src = Path(__file__).parent / "native" / "traverse.cpp"
        key = hashlib.sha256(src.read_bytes()).hexdigest()[:20]
        library = Path(tempfile.gettempdir()) / ("rainman-cpu-" + key) / (
            "traverse.dll" if os.name == "nt" else "traverse.so")
        phases["native_cached_before"] = library.exists()
        t = time.perf_counter()
        native()
        phases["native_load_or_compile_s"] = time.perf_counter() - t
    t = time.perf_counter()
    game = make_game(4, boards, stack)
    phases["game_build_compile_s"] = time.perf_counter() - t
    t = time.perf_counter()
    metric = LayeredMetrics(game)
    phases["metric_prepare_s"] = time.perf_counter() - t
    t = time.perf_counter()
    solver = Solver(game) if method == "cfr_plus" else SampledHU(ranges(4), boards,
                                                     stacks=tuple(stack), seed=seed)
    phases["solver_init_s"] = time.perf_counter() - t
    train = check = 0.0
    rows = []
    for i in range(1, max(CHECKPOINTS[method]) + 1):
        t = time.perf_counter()
        solver.step()
        train += time.perf_counter() - t
        if i in CHECKPOINTS[method]:
            t = time.perf_counter()
            policy = solver.average() if method == "cfr_plus" else solver.policy_for(game)
            q = quality(metric, policy)["exploitability"]
            check += time.perf_counter() - t
            rows.append({"iterations": i, "exploitability": q,
                         "training_s": train, "quality_checks_s": check,
                         "elapsed_s": time.perf_counter() - process_start})
    if method == "mccfr":
        solver.clear_caches()
    try:
        import resource
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        peak_bytes = peak * (1 if sys.platform == "darwin" else 1024)
    except ImportError:
        peak_bytes = None
    return {"method": method, "nodes": len(game.owner), "game_sha256": game.sha256,
            "seed": seed, "phases": phases, "checkpoints": rows, "first_hits": first_hits(rows),
            "peak_rss_bytes": peak_bytes, "worker_elapsed_s": time.perf_counter() - start,
            "python": platform.python_version(), "numpy": np.__version__}


def hardware():
    model = platform.processor()
    cpuinfo = Path("/proc/cpuinfo")
    if cpuinfo.exists():
        model = next((line.split(":", 1)[1].strip() for line in cpuinfo.read_text().splitlines()
                      if line.startswith("model name")), model)
    try:
        compiler = subprocess.run([os.environ.get("CXX", "g++"), "--version"],
                                  capture_output=True, text=True, check=True).stdout.splitlines()[0]
    except (OSError, subprocess.SubprocessError, IndexError):
        compiler = None
    return {"cpu": model, "logical_cpus": os.cpu_count(),
            "affinity_cpus": len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else None,
            "platform": platform.platform(), "compiler": compiler,
            "device": "CPU", "blas_threads": 1}


def aggregate(records):
    out = {}
    for method in CHECKPOINTS:
        for mode in ("cold", "warm"):
            group = [r for r in records if r["method"] == method and r["cache_mode"] == mode]
            if not group:
                raise ValueError("missing timing group")
            hits = {}
            for threshold in THRESHOLDS:
                observed = [r["first_hits"][str(threshold)]["elapsed_s"] for r in group
                            if r["first_hits"][str(threshold)] is not None]
                hits[str(threshold)] = {"reached": len(observed), "runs": len(group),
                    "median_s": float(np.median(observed)) if observed else None,
                    "range_s": [min(observed), max(observed)] if observed else None}
            rss = [r["peak_rss_bytes"] for r in group if r["peak_rss_bytes"] is not None]
            out[f"{method}/{mode}"] = {"first_hits": hits,
                "process_wall_median_s": float(np.median([r["process_wall_s"] for r in group])),
                "peak_rss_median_bytes": float(np.median(rss)) if rss else None}
    return out


def run(output):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    records = []
    for method in CHECKPOINTS:
        for repeat in range(3):
            with tempfile.TemporaryDirectory(prefix="rainman-timing-") as cache:
                for mode in ("cold", "warm"):
                    env = dict(os.environ, TMPDIR=cache, OPENBLAS_NUM_THREADS="1")
                    t = time.perf_counter()
                    env["RAINMAN_TIMING_START"] = str(t)
                    proc = subprocess.run([sys.executable, "-m", "stage06.depth_timing",
                                           "--worker", method], env=env, capture_output=True,
                                          text=True, check=True)
                    row = json.loads(proc.stdout)
                    row.update({"cache_mode": mode, "repeat": repeat,
                                "process_wall_s": time.perf_counter() - t})
                    records.append(row)
    atomic_json(output / "results.json", {"schema": "rainman.hu_depth_timing/1",
        "depth_bb": 100, "width": 4, "thresholds_chips": THRESHOLDS, "hardware": hardware(),
        "scope": "source-game exact BR; first observed checkpoint, including process startup, setup and checks",
        "records": records, "summary": aggregate(records)})


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--worker", choices=CHECKPOINTS)
    p.add_argument("--output", default="stage06/data/depth_timing_v1")
    args = p.parse_args()
    if args.worker:
        print(json.dumps(worker(args.worker), allow_nan=False))
    else:
        run(args.output)
