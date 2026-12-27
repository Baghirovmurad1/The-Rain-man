"""Paired HU study of preflop action abstraction, board coverage and MCCFR."""
import argparse
import gc
import json
from pathlib import Path
import platform
import time

import numpy as np

from .action_grid import PreflopGrid
from .cpu import Solver
from .error_separation import configuration, quality, ranges
from .game import compile_game
from .layered_metrics import LayeredMetrics
from .metrics import check_policy
from .preflop import build
from .sampled_hu import SampledHU
from .strategic import StrategicHU
from .strategic_study import atomic_json, extract_preflop, seed_for

RICH = PreflopGrid()
COARSE = PreflopGrid(multipliers=(), shove_only=False)


def config():
    base = configuration(seed=20261303, widths=(4, 8), sizes=(6, 12), reps=3,
                         tasks=4, task_boards=6)
    base.update({"schema": "rainman.hu_action_grid_study/1", "stacks": [1000, 1000],
                 "max_preflop_raises": RICH.max_raises,
                 "rich_grid": RICH.specification(), "coarse_grid": COARSE.specification(),
                 "projection": "shared preflop actions by label; new actions zero; absent infosets uniform",
                 "target": "rich grid with common target CFR+ postflop"})
    return base


def make_game(width, boards, grid):
    continuation = StrategicHU(boards, big_blind=10, pot_fractions=("1/2", "1"), max_bets=1)
    spec = build((1000, 1000), ranges(width), continuation, small_blind=5, big_blind=10,
                 open_to=grid.open_to, raise_multipliers=grid.multipliers,
                 max_raises=grid.max_raises, preflop_grid=grid, max_nodes=5000000)
    return compile_game(spec, constant_sum=0)


def project(game, reference, rows):
    lookup = {(p, key): (actions, probs) for p, key, actions, probs in rows}
    out = reference.copy()
    missing = 0
    for i, key in enumerate(game.keys):
        if "board:" in key[1]:
            continue
        a, b = game.info_offsets[i:i+2]
        if key not in lookup:
            out[a:b] = 1 / (b-a)
            missing += 1
            continue
        actions, probs = lookup[key]
        legal = list(game.actions[i])
        if len(actions) != len(probs) or len(set(actions)) != len(actions) or not set(actions) <= set(legal):
            raise ValueError("source actions must be a subset of target actions")
        out[a:b] = 0
        for action, prob in zip(actions, probs):
            out[a + legal.index(action)] = prob
    check_policy(game, out)
    return out, missing


def solve_reference(game, iterations):
    solver = Solver(game)
    for _ in range(iterations):
        solver.step()
    return solver.average()


def fit_one(c, width, rep, size):
    boards = c["training_boards"][rep][:size]
    start = time.perf_counter()
    coarse = make_game(width, boards, COARSE)
    coarse_metric = LayeredMetrics(coarse)
    ref = solve_reference(coarse, c["reference_iterations"])
    coarse_q = quality(coarse_metric, ref)
    coarse_rows = extract_preflop(coarse, ref)
    coarse_hash = coarse.sha256
    del coarse, coarse_metric, ref
    gc.collect()
    coarse_s = time.perf_counter() - start
    t = time.perf_counter()
    game = make_game(width, boards, RICH)
    metric = LayeredMetrics(game)
    build_s = time.perf_counter() - t
    t = time.perf_counter()
    ref = solve_reference(game, c["reference_iterations"])
    ref_q = quality(metric, ref)
    ref_rows = extract_preflop(game, ref)
    ref_s = time.perf_counter() - t
    solver = SampledHU(ranges(width), boards, stacks=tuple(c["stacks"]),
                       open_to=RICH.open_to, max_raises=RICH.max_raises, preflop_grid=RICH,
                       seed=seed_for(c["seed"], f"grid_solver_{width}_{size}", rep))
    checkpoints = []
    t = time.perf_counter()
    try:
        for i in range(1, max(c["checkpoints"]) + 1):
            solver.step()
            if i in c["checkpoints"]:
                checkpoints.append({"iterations": i, "source": quality(metric, solver.policy_for(game)),
                                    "preflop": solver.preflop_rows(), "infosets": len(solver.entries),
                                    "visited_boards": len(solver.seen_boards),
                                    "elapsed_s": time.perf_counter() - t})
    finally:
        solver.clear_caches()
    return {"width": width, "replicate": rep, "boards": size, "game_sha256": game.sha256,
            "coarse_game_sha256": coarse_hash, "nodes": len(game.owner),
            "coarse_reference": coarse_q, "coarse_preflop": coarse_rows,
            "rich_reference": ref_q, "rich_preflop": ref_rows, "checkpoints": checkpoints,
            "seconds": {"coarse_total": coarse_s, "rich_build_metric": build_s,
                        "rich_reference": ref_s, "mccfr_and_checks": time.perf_counter()-t,
                        "total": time.perf_counter()-start}}


def score_target(c, width, task, models):
    t = time.perf_counter()
    game = make_game(width, c["target_boards"][task], RICH)
    metric = LayeredMetrics(game)
    ref = solve_reference(game, c["reference_iterations"])
    result = {"width": width, "task": task, "game_sha256": game.sha256, "nodes": len(game.owner),
              "reference": quality(metric, ref), "scores": []}
    for m in models:
        if m["width"] != width:
            continue
        p, missing_coarse = project(game, ref, m["coarse_preflop"])
        coarse = quality(metric, p)["exploitability"]
        p, missing_rich = project(game, ref, m["rich_preflop"])
        if missing_rich:
            raise ValueError("rich reference missing preflop information sets")
        rich = quality(metric, p)["exploitability"]
        for cp in m["checkpoints"]:
            p, missing = project(game, ref, cp["preflop"])
            sampled = quality(metric, p)["exploitability"]
            result["scores"].append({"replicate": m["replicate"], "boards": m["boards"],
                "iterations": cp["iterations"], "coarse_transfer": coarse, "rich_transfer": rich,
                "sampled_transfer": sampled, "missing_coarse": missing_coarse,
                "missing_sampled": missing})
    result["seconds"] = time.perf_counter()-t
    return result


def analyze(c, models, targets, draws=5000):
    if draws < 1:
        raise ValueError("positive bootstrap count required")
    expected_m = {(w, r, n) for w in c["widths"] for r in range(c["replicates"]) for n in c["sizes"]}
    expected_t = {(w, t) for w in c["widths"] for t in range(c["tasks"])}
    if (len(models) != len(expected_m) or {(m["width"],m["replicate"],m["boards"]) for m in models} != expected_m
        or len(targets) != len(expected_t) or {(t["width"],t["task"]) for t in targets} != expected_t):
        raise ValueError("incomplete study")
    nr, nt = c["replicates"], c["tasks"]
    rng = np.random.default_rng(seed_for(c["seed"], "grid_bootstrap", 0))
    ri, ti = rng.integers(0,nr,(draws,nr)), rng.integers(0,nt,(draws,nt))
    def stats(a):
        if a.shape != (nr,nt) or not np.isfinite(a).all():
            raise ValueError("invalid observations")
        boot = a[ri[:,:,None], ti[:,None,:]].mean(axis=(1,2))
        return {"mean": float(a.mean()), "ci95": np.quantile(boot,[.025,.975]).tolist(),
                "replicate_means": a.mean(axis=1).tolist()}
    out, arrays = {}, {}
    for w in c["widths"]:
        ms = {(m["replicate"],m["boards"]):m for m in models if m["width"] == w}
        ts = {t["task"]:t for t in targets if t["width"] == w}
        for n in c["sizes"]:
            for step in c["checkpoints"]:
                a = {k: np.empty((nr,nt)) for k in ("source_mccfr", "source_rich_reference",
                    "source_coarse_reference", "target_reference", "coarse_transfer",
                    "rich_transfer", "sampled_transfer")}
                for r in range(nr):
                    m = ms[r,n]
                    cp = next(x for x in m["checkpoints"] if x["iterations"] == step)
                    for t in range(nt):
                        hits = [s for s in ts[t]["scores"] if (s["replicate"],s["boards"],s["iterations"]) == (r,n,step)]
                        if len(hits) != 1:
                            raise ValueError("missing or duplicate score")
                        s = hits[0]
                        vals = (cp["source"]["exploitability"], m["rich_reference"]["exploitability"],
                                m["coarse_reference"]["exploitability"], ts[t]["reference"]["exploitability"],
                                s["coarse_transfer"],s["rich_transfer"],s["sampled_transfer"])
                        for k,v in zip(a,vals):
                            a[k][r,t] = v
                a["action_gap"] = a["coarse_transfer"] - a["rich_transfer"]
                a["board_gap"] = a["rich_transfer"] - a["target_reference"]
                a["training_delta"] = a["sampled_transfer"] - a["rich_transfer"]
                arrays[w,n,step] = a
                out[f"{w}/{n}/{step}"] = {k:stats(v) for k,v in a.items()}
    contrasts = {}
    for w in c["widths"]:
        first = c["sizes"][0]
        for n in c["sizes"][1:]:
            for step in c["checkpoints"]:
                a,b = arrays[w,n,step],arrays[w,first,step]
                contrasts[f"{w}/{n}-{first}/{step}"] = {k:stats(a[k]-b[k]) for k in a}
    return {"schema": "rainman.hu_action_grid_analysis/1", "units": "chips per hand",
            "bootstrap_draws": draws, "intervals": "paired crossed resampling of training replicates and targets",
            "by_width_boards_iterations": out, "paired_board_contrasts": contrasts,
            "environment": {"python": platform.python_version(), "numpy": np.__version__}}


def run(output, analyze_only=False):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    c = config()
    manifest = output / "config.json"
    if manifest.exists() and json.loads(manifest.read_text()) != c:
        raise ValueError("configuration differs")
    if not manifest.exists():
        if analyze_only:
            raise ValueError("missing configuration")
        atomic_json(manifest,c)
    md, td = output / "models", output / "targets"
    md.mkdir(exist_ok=True); td.mkdir(exist_ok=True)
    models, targets = [], []
    for w in c["widths"]:
        for r in range(c["replicates"]):
            for n in c["sizes"]:
                p = md / f"w{w}_r{r}_n{n}.json"
                if p.exists():
                    row = json.loads(p.read_text())
                elif analyze_only:
                    raise ValueError(f"missing {p}")
                else:
                    row = fit_one(c,w,r,n)
                    atomic_json(p,row)
                    print(f"fit {w}/{r}/{n} {row['nodes']} nodes",flush=True)
                models.append(row)
                gc.collect()
    for w in c["widths"]:
        for t in range(c["tasks"]):
            p = td / f"w{w}_t{t}.json"
            if p.exists():
                row = json.loads(p.read_text())
            elif analyze_only:
                raise ValueError(f"missing {p}")
            else:
                row = score_target(c,w,t,models)
                atomic_json(p,row)
                print(f"target {w}/{t}",flush=True)
            targets.append(row)
            gc.collect()
    atomic_json(output / "analysis.json",analyze(c,models,targets))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--output",default="stage06/data/action_grid_v1")
    p.add_argument("--analyze-only",action="store_true")
    args = p.parse_args()
    run(args.output,args.analyze_only)
