"""Compare single and multiple preflop sizes on matched HU tasks."""
import argparse
import gc
import json
from pathlib import Path
import time

import numpy as np

from .action_grid import PreflopGrid
from .cpu import Solver
from .error_separation import configuration, quality, ranges
from .game import compile_game
from .grid_study import project
from .layered_metrics import LayeredMetrics
from .preflop import build
from .sampled_hu import SampledHU
from .strategic import StrategicHU
from .strategic_study import atomic_json, extract_preflop, seed_for

SINGLE = PreflopGrid()
MULTI = PreflopGrid(open_to=(20, 25), alternatives=(("2.5", "3"), ("2", "2.2", "2.5")))


def config():
    c = configuration(seed=20261305, widths=(2, 4), sizes=(6, 12), reps=2,
                      tasks=3, task_boards=6, checkpoints=(2000, 10000, 30000))
    c.update(schema="rainman.hu_multi_size/1", stacks=[1000, 1000],
             single=SINGLE.specification(), multi=MULTI.specification())
    return c


def game(width, boards, grid):
    cont = StrategicHU(boards, big_blind=10, pot_fractions=("1/2", "1"), max_bets=1)
    return compile_game(build((1000,1000), ranges(width), cont, small_blind=5, big_blind=10,
        open_to=grid.open_to, max_raises=grid.max_raises, preflop_grid=grid,
        max_nodes=5000000), constant_sum=0)


def fit(c, w, r, n):
    boards = c["training_boards"][r][:n]
    start = time.perf_counter()
    rows = {"width": w, "replicate": r, "boards": n}
    for name, grid in (("single", SINGLE), ("multi", MULTI)):
        t = time.perf_counter()
        g = game(w, boards, grid)
        metric = LayeredMetrics(g)
        solver = Solver(g)
        for _ in range(c["reference_iterations"]):
            solver.step()
        ref = solver.average()
        rows[name] = {"reference": quality(metric, ref), "preflop": extract_preflop(g, ref),
                      "nodes": len(g.owner), "sha256": g.sha256,
                      "seconds": time.perf_counter()-t}
        del solver, ref
        if name == "multi":
            s = SampledHU(ranges(w), boards, stacks=(1000,1000), max_raises=grid.max_raises,
                          preflop_grid=grid, seed=seed_for(c["seed"], f"multi_{w}_{n}", r))
            rows["checkpoints"] = []
            try:
                for i in range(1, max(c["checkpoints"])+1):
                    s.step()
                    if i in c["checkpoints"]:
                        rows["checkpoints"].append({"iterations": i, "source": quality(metric,s.policy_for(g)),
                                                    "preflop": s.preflop_rows()})
            finally:
                s.clear_caches()
            del s
        del metric, g
        gc.collect()
    rows["seconds"] = time.perf_counter()-start
    return rows


def score(c, w, t, models):
    g = game(w,c["target_boards"][t],MULTI)
    metric = LayeredMetrics(g)
    solver = Solver(g)
    for _ in range(c["reference_iterations"]):
        solver.step()
    ref = solver.average()
    out = {"width":w,"task":t,"reference":quality(metric,ref),"scores":[]}
    for m in models:
        if m["width"] != w: continue
        p,missing = project(g,ref,m["single"]["preflop"])
        single = quality(metric,p)["exploitability"]
        p,missing_multi = project(g,ref,m["multi"]["preflop"])
        if missing_multi: raise ValueError("missing reference information sets")
        multi = quality(metric,p)["exploitability"]
        for cp in m["checkpoints"]:
            p,miss = project(g,ref,cp["preflop"])
            out["scores"].append({"replicate":m["replicate"],"boards":m["boards"],
                "iterations":cp["iterations"],"single":single,"multi":multi,
                "sampled":quality(metric,p)["exploitability"],"missing":miss})
    return out


def analyze(c, models, targets):
    nr, nt = c["replicates"], c["tasks"]
    if len(models) != len(c["widths"])*nr*len(c["sizes"]) or len(targets) != len(c["widths"])*nt:
        raise ValueError("incomplete study")
    rng = np.random.default_rng(seed_for(c["seed"],"multi_boot",0))
    ri,ti = rng.integers(0,nr,(5000,nr)),rng.integers(0,nt,(5000,nt))
    def stats(a):
        if not np.isfinite(a).all(): raise ValueError("nonfinite scores")
        b=a[ri[:,:,None],ti[:,None,:]].mean(axis=(1,2))
        return {"mean":float(a.mean()),"ci95":np.quantile(b,[.025,.975]).tolist()}
    out={}
    for w in c["widths"]:
        ms={(m["replicate"],m["boards"]):m for m in models if m["width"]==w}
        ts={t["task"]:t for t in targets if t["width"]==w}
        for n in c["sizes"]:
            for i in c["checkpoints"]:
                a={k:np.empty((nr,nt)) for k in ("single","multi","sampled","target","source_mccfr")}
                for r in range(nr):
                    cp=next(x for x in ms[r,n]["checkpoints"] if x["iterations"]==i)
                    for t in range(nt):
                        hits=[s for s in ts[t]["scores"] if (s["replicate"],s["boards"],s["iterations"])==(r,n,i)]
                        if len(hits)!=1: raise ValueError("missing or duplicate score")
                        s=hits[0]
                        vals=(s["single"],s["multi"],s["sampled"],ts[t]["reference"]["exploitability"],cp["source"]["exploitability"])
                        for k,v in zip(a,vals): a[k][r,t]=v
                a["grid_gap"]=a["single"]-a["multi"]
                a["board_gap"]=a["multi"]-a["target"]
                a["training_delta"]=a["sampled"]-a["multi"]
                out[f"{w}/{n}/{i}"]={k:stats(v) for k,v in a.items()}
    return {"schema":"rainman.hu_multi_size_analysis/1","units":"chips per hand",
            "bootstrap_draws":5000,"groups":out}


def run(output, analyze_only=False):
    d=Path(output); d.mkdir(parents=True,exist_ok=True)
    c=config(); manifest=d/"config.json"
    if manifest.exists() and json.loads(manifest.read_text())!=c: raise ValueError("configuration differs")
    if not manifest.exists():
        if analyze_only: raise ValueError("missing configuration")
        atomic_json(manifest,c)
    md,td=d/"models",d/"targets"; md.mkdir(exist_ok=True);td.mkdir(exist_ok=True)
    models=[]; targets=[]
    for w in c["widths"]:
        for r in range(c["replicates"]):
            for n in c["sizes"]:
                p=md/f"w{w}_r{r}_n{n}.json"
                if p.exists(): row=json.loads(p.read_text())
                elif analyze_only: raise ValueError(f"missing {p}")
                else:
                    row=fit(c,w,r,n);atomic_json(p,row)
                    print(f"fit {w}/{r}/{n}",flush=True)
                models.append(row);gc.collect()
    for w in c["widths"]:
        for t in range(c["tasks"]):
            p=td/f"w{w}_t{t}.json"
            if p.exists(): row=json.loads(p.read_text())
            elif analyze_only: raise ValueError(f"missing {p}")
            else:
                row=score(c,w,t,models);atomic_json(p,row)
                print(f"target {w}/{t}",flush=True)
            targets.append(row);gc.collect()
    atomic_json(d/"analysis.json",analyze(c,models,targets))


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--output",default="stage06/data/multi_size_v1")
    p.add_argument("--analyze-only",action="store_true")
    a=p.parse_args();run(a.output,a.analyze_only)
