"""Larger public-pool MCCFR extension for the rich preflop grid."""
import argparse
import gc
import json
from pathlib import Path
import time

import numpy as np

from .error_separation import configuration, quality, ranges
from .grid_study import RICH, make_game, project, solve_reference
from .layered_metrics import LayeredMetrics
from .sampled_hu import SampledHU
from .strategic_study import atomic_json, seed_for


def config():
    c = configuration(seed=20261304, widths=(16,), sizes=(100, 500), reps=2,
                      tasks=3, task_boards=3)
    c.update({"schema": "rainman.hu_rich_sampled/1", "stacks": [1000, 1000],
              "max_preflop_raises": RICH.max_raises, "rich_grid": RICH.specification(),
              "evaluation": "rich target exact BR with common target CFR+ postflop",
              "source_quality": "sampled training only; full source BR not computed"})
    return c


def fit(c, rep, size):
    start = time.perf_counter()
    boards = c["training_boards"][rep][:size]
    solver = SampledHU(ranges(16), boards, stacks=(1000,1000), open_to=RICH.open_to,
                       max_raises=RICH.max_raises, preflop_grid=RICH,
                       seed=seed_for(c["seed"], f"rich_large_{size}", rep))
    cps = []
    try:
        for i in range(1, max(c["checkpoints"])+1):
            solver.step()
            if i in c["checkpoints"]:
                cps.append({"iterations": i, "preflop": solver.preflop_rows(),
                            "infosets": len(solver.entries), "visited_boards": len(solver.seen_boards),
                            "seconds": time.perf_counter()-start})
    finally:
        solver.clear_caches()
    return {"replicate": rep, "boards": size, "checkpoints": cps,
            "seconds": time.perf_counter()-start}


def score(c, task, models):
    start = time.perf_counter()
    game = make_game(16, c["target_boards"][task], RICH)
    metric = LayeredMetrics(game)
    ref = solve_reference(game, c["reference_iterations"])
    out = {"task": task, "game_sha256": game.sha256, "nodes": len(game.owner),
           "reference": quality(metric, ref), "scores": []}
    for m in models:
        for cp in m["checkpoints"]:
            policy, missing = project(game, ref, cp["preflop"])
            out["scores"].append({"replicate": m["replicate"], "boards": m["boards"],
                "iterations": cp["iterations"], "exploitability": quality(metric, policy)["exploitability"],
                "missing_preflop": missing})
    out["seconds"] = time.perf_counter()-start
    return out


def analyze(c, models, targets, draws=5000):
    expected = {(r,n) for r in range(c["replicates"]) for n in c["sizes"]}
    if (draws < 1 or len(models) != len(expected) or
        {(m["replicate"],m["boards"]) for m in models} != expected or
        len(targets) != c["tasks"] or {t["task"] for t in targets} != set(range(c["tasks"]))):
        raise ValueError("incomplete study")
    nr, nt = c["replicates"], c["tasks"]
    rng = np.random.default_rng(seed_for(c["seed"], "rich_large_bootstrap", 0))
    ri, ti = rng.integers(0,nr,(draws,nr)), rng.integers(0,nt,(draws,nt))
    def stats(a):
        if a.shape != (nr,nt) or not np.isfinite(a).all():
            raise ValueError("invalid scores")
        b = a[ri[:,:,None],ti[:,None,:]].mean(axis=(1,2))
        return {"mean": float(a.mean()), "ci95": np.quantile(b,[.025,.975]).tolist(),
                "replicate_means": a.mean(axis=1).tolist()}
    out, arrays = {}, {}
    for n in c["sizes"]:
        for i in c["checkpoints"]:
            a = np.empty((nr,nt))
            for r in range(nr):
                for t in targets:
                    matches = [s for s in t["scores"] if (s["replicate"],s["boards"],s["iterations"]) == (r,n,i)]
                    if len(matches) != 1:
                        raise ValueError("missing or duplicate score")
                    a[r,t["task"]] = matches[0]["exploitability"]
            arrays[n,i] = a
            out[f"{n}/{i}"] = stats(a)
    contrasts = {f"{n}-{c['sizes'][0]}/{i}": stats(arrays[n,i]-arrays[c["sizes"][0],i])
                 for n in c["sizes"][1:] for i in c["checkpoints"]}
    return {"schema": "rainman.hu_rich_sampled_analysis/1", "units": "chips per hand",
            "bootstrap_draws": draws, "by_boards_iterations": out, "paired_board_contrasts": contrasts,
            "target_reference_mean": float(np.mean([t["reference"]["exploitability"] for t in targets]))}


def run(output, analyze_only=False):
    d = Path(output)
    d.mkdir(parents=True, exist_ok=True)
    c = config()
    manifest = d / "config.json"
    if manifest.exists():
        if json.loads(manifest.read_text()) != c:
            raise ValueError("configuration differs")
    elif analyze_only:
        raise ValueError("missing configuration")
    else:
        atomic_json(manifest,c)
    md, td = d / "models", d / "targets"
    md.mkdir(exist_ok=True); td.mkdir(exist_ok=True)
    models, targets = [], []
    for r in range(c["replicates"]):
        for n in c["sizes"]:
            p = md / f"r{r}_n{n}.json"
            if p.exists(): row = json.loads(p.read_text())
            elif analyze_only: raise ValueError(f"missing {p}")
            else:
                row = fit(c,r,n); atomic_json(p,row)
                print(f"fit {r}/{n}",flush=True)
            models.append(row)
            gc.collect()
    for t in range(c["tasks"]):
        p = td / f"t{t}.json"
        if p.exists(): row = json.loads(p.read_text())
        elif analyze_only: raise ValueError(f"missing {p}")
        else:
            row = score(c,t,models); atomic_json(p,row)
            print(f"target {t}",flush=True)
        targets.append(row)
        gc.collect()
    atomic_json(d / "analysis.json",analyze(c,models,targets))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--output",default="stage06/data/action_grid_sampled_v1")
    p.add_argument("--analyze-only",action="store_true")
    a = p.parse_args()
    run(a.output,a.analyze_only)
