"""Time to observed quality on the same small multi-size HU game."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import numpy as np

from .cpu import Solver
from .depth_timing import first_hits, hardware
from .error_separation import quality, ranges
from .layered_metrics import LayeredMetrics
from .multi_size_study import MULTI, config, game
from .sampled_hu import SampledHU
from .strategic_study import atomic_json, seed_for

THRESHOLDS = (10., 5., 1.)


def worker(method):
    start = float(os.environ["RAINMAN_START"])
    c = config()
    boards = c["training_boards"][0][:6]
    t = time.perf_counter()
    g = game(2, boards, MULTI)
    metric = LayeredMetrics(g)
    setup = time.perf_counter()-t
    solver = Solver(g) if method == "cfr_plus" else SampledHU(
        ranges(2), boards, stacks=(1000,1000), max_raises=MULTI.max_raises,
        preflop_grid=MULTI, seed=seed_for(c["seed"], "multi_timing", 0))
    checkpoints = (1, 10, 50, 100, 250, 500) if method == "cfr_plus" else (100, 500, 2000, 10000, 30000)
    rows = []
    for i in range(1,max(checkpoints)+1):
        solver.step()
        if i in checkpoints:
            p = solver.average() if method == "cfr_plus" else solver.policy_for(g)
            q = quality(metric,p)["exploitability"]
            rows.append({"iterations":i, "exploitability":q, "elapsed_s":time.perf_counter()-start})
    if method == "mccfr": solver.clear_caches()
    try:
        import resource
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        rss = peak * (1 if sys.platform == "darwin" else 1024)
    except ImportError:
        rss = None
    return {"method":method, "nodes":len(g.owner), "game_sha256":g.sha256,
            "setup_s":setup, "checkpoints":rows, "first_hits":first_hits(rows,THRESHOLDS),
            "peak_rss_bytes":rss}


def run(output):
    records=[]
    for method in ("cfr_plus","mccfr"):
        for repeat in range(3):
            t=time.perf_counter()
            env=dict(os.environ, OPENBLAS_NUM_THREADS="1", RAINMAN_START=str(t))
            p=subprocess.run([sys.executable,"-m","stage06.multi_size_timing","--worker",method],
                             env=env, capture_output=True,text=True,check=True)
            row=json.loads(p.stdout)
            row.update(repeat=repeat, process_wall_s=time.perf_counter()-t)
            records.append(row)
    summary={}
    for method in ("cfr_plus","mccfr"):
        group=[r for r in records if r["method"]==method]
        hits={}
        for threshold in THRESHOLDS:
            values=[r["first_hits"][str(threshold)]["elapsed_s"] for r in group
                    if r["first_hits"][str(threshold)] is not None]
            hits[str(threshold)]={"reached":len(values),"runs":len(group),
                "median_s":float(np.median(values)) if values else None,
                "range_s":[min(values),max(values)] if values else None}
        summary[method]={"first_hits":hits, "peak_rss_median_bytes":float(np.median(
            [r["peak_rss_bytes"] for r in group if r["peak_rss_bytes"] is not None]))
            if any(r["peak_rss_bytes"] is not None for r in group) else None}
    atomic_json(Path(output), {"schema":"rainman.multi_size_timing/1", "hardware":hardware(),
        "scope":"2 combinations, 6 boards, 100 bb; process startup through first observed exact source BR threshold",
        "cache":"native library shared across runs; cache state depends on environment",
        "records":records,"summary":summary})


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--worker",choices=("cfr_plus","mccfr"))
    p.add_argument("--output",default="stage06/data/multi_size_timing_v1.json")
    a=p.parse_args()
    if a.worker: print(json.dumps(worker(a.worker),allow_nan=False))
    else: run(a.output)
