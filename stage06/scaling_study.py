"""HU range/board scaling study using external-sampling MCCFR.

Each model trains on a finite runout pool. Held-out games use the same private
ranges and a separately trained target postflop policy for all comparisons.
"""
import argparse
import gc
import json
from pathlib import Path
import platform
import random
import time

import numpy as np

from .cards import DECK, joint_ranges, parse
from .game import compile_game
from .layered_metrics import LayeredMetrics
from .preflop import build
from .sampled_hu import SampledHU
from .strategic import StrategicHU
from .strategic_study import atomic_json, seed_for, solve

RANGES = (
    ("AsKs", "AhKh", "AdKd", "AcKc", "AsQs", "AhQh", "KsQs", "KhQh",
     "AsJs", "QhJh", "TsTh", "9s9h"),
    ("AcQc", "AdQd", "AhJh", "KsJs", "QsJs", "QdQh", "JcJd", "TcTd",
     "9c9d", "8s8h", "KcQc", "AsKd"),
)


def ranges():
    return [{parse(h): 1.0 for h in row} for row in RANGES]


def boards_from_seed(seed, count, banned=()):
    rng = random.Random(seed)
    seen, result, banned = set(), [], set(banned)
    while len(result) < count:
        raw = tuple(rng.sample(DECK, 5))
        board = tuple(sorted(raw[:3])) + raw[3:]
        if board in seen or board[:3] in banned:
            continue
        seen.add(board)
        result.append(board)
    return result


def config_for(sizes, replicates, checkpoints, tasks, task_boards, seed, reference_iterations):
    if (not sizes or not checkpoints or sorted(set(sizes)) != list(sizes)
            or sorted(set(checkpoints)) != list(checkpoints)
            or min(*sizes, *checkpoints, replicates, tasks, task_boards, reference_iterations) < 1):
        raise ValueError("positive increasing sizes/checkpoints and positive counts required")
    training = [boards_from_seed(seed_for(seed, "scaling_train", r), max(sizes))
                for r in range(replicates)]
    banned = {tuple(b[:3]) for row in training for b in row}
    deals = tuple(joint_ranges(ranges()))
    targets = []
    for i in range(tasks):
        attempt = 0
        while True:
            boards = boards_from_seed(seed_for(seed, f"scaling_target_{i}", attempt),
                                      task_boards, banned)
            if all(any(not set(h[0] + h[1]).intersection(b) for b in boards) for h in deals):
                targets.append(boards)
                break
            attempt += 1
    return {"schema": "rainman.hu_scaling/1", "seed": seed, "sizes": list(sizes),
            "replicates": replicates, "checkpoints": list(checkpoints), "tasks": tasks,
            "task_boards": task_boards, "reference_iterations": reference_iterations,
            "ranges": RANGES, "training_boards": training, "target_boards": targets,
            "stacks": [100, 100], "blinds": [5, 10], "open_to": [25],
            "max_preflop_raises": 1, "pot_bets": ["1/2", "1"], "max_postflop_bets": 1,
            "training": "external-sampling MCCFR, vanilla regret matching, alternating updates",
            "chance": "weighted compatible private deal, then uniform compatible listed runout",
            "evaluation": "exact restricted-tree best response; target-trained postflop policy"}


def make_target(boards):
    c = StrategicHU(boards, big_blind=10, pot_fractions=("1/2", "1"), max_bets=1)
    return compile_game(build((100, 100), ranges(), c, small_blind=5, big_blind=10,
                              open_to=(25,), max_raises=1, max_nodes=2000000),
                        constant_sum=0)


def apply_rows(game, reference, rows):
    lookup = {(p, k): (actions, probs) for p, k, actions, probs in rows}
    policy = reference.copy()
    missing = total = 0
    for i, key in enumerate(game.keys):
        if "board:" in key[1]:
            continue
        total += 1
        a, b = game.info_offsets[i:i+2]
        if key not in lookup:
            policy[a:b] = 1 / (b-a)
            missing += 1
            continue
        actions, probs = lookup[key]
        if list(game.actions[i]) != actions:
            raise ValueError("preflop action mismatch")
        policy[a:b] = probs
    return policy, missing, total


def train(config, output):
    directory = output / "models"
    directory.mkdir(exist_ok=True)
    models = []
    for r, boards in enumerate(config["training_boards"]):
        for size in config["sizes"]:
            path = directory / f"rep{r}_n{size}.json"
            if path.exists():
                models.append(json.loads(path.read_text(encoding="utf-8")))
                continue
            t0 = time.perf_counter()
            solver = SampledHU(ranges(), boards[:size],
                               seed=seed_for(config["seed"], f"scaling_solver_{size}", r))
            checkpoints = []
            for iteration in range(1, max(config["checkpoints"]) + 1):
                solver.step()
                if iteration in config["checkpoints"]:
                    checkpoints.append({"iterations": iteration, "infosets": len(solver.entries),
                                        "visited_boards": len(solver.seen_boards),
                                        "deal_draws": solver.deal_draws,
                                        "seconds": time.perf_counter()-t0,
                                        "preflop": solver.preflop_rows()})
            row = {"replicate": r, "boards": size, "checkpoints": checkpoints}
            atomic_json(path, row)
            models.append(row)
            solver.clear_caches()
            del solver
            gc.collect()
            print(f"trained rep={r} boards={size}", flush=True)
    return models


def score_task(index, boards, config, models):
    t0 = time.perf_counter()
    game = make_target(boards)
    reference = solve(game, config["reference_iterations"])
    metric = LayeredMetrics(game)
    ref = metric.quality(reference, zero_sum=True)["exploitability"]
    scores = []
    for model in models:
        for checkpoint in model["checkpoints"]:
            policy, missing, total = apply_rows(game, reference, checkpoint["preflop"])
            q = metric.quality(policy, zero_sum=True)
            scores.append({"replicate": model["replicate"], "boards": model["boards"],
                           "iterations": checkpoint["iterations"],
                           "exploitability": q["exploitability"], "gains": q["deviation_gains"],
                           "missing_preflop_infosets": missing, "preflop_infosets": total})
    return {"task": index, "game_sha256": game.sha256, "nodes": len(game.owner),
            "reference_exploitability": ref, "scores": scores, "seconds": time.perf_counter()-t0}


def summarize(config, records, bootstrap=2000):
    sizes, steps, reps, tasks = (config["sizes"], config["checkpoints"],
                                config["replicates"], config["tasks"])
    if len(records) != tasks or {r["task"] for r in records} != set(range(tasks)):
        raise ValueError("complete task records required")
    keys = [(n, t) for n in sizes for t in steps]
    expected = {(r, n, t) for r in range(reps) for n, t in keys}
    data = np.empty((reps, len(keys), tasks))
    missing = np.empty_like(data)
    for record in records:
        found = [(x["replicate"], x["boards"], x["iterations"]) for x in record["scores"]]
        if len(found) != len(expected) or set(found) != expected:
            raise ValueError("incomplete scores")
        for row in record["scores"]:
            r, n, t = row["replicate"], row["boards"], row["iterations"]
            j = keys.index((n, t))
            data[r, j, record["task"]] = row["exploitability"]
            missing[r, j, record["task"]] = row["missing_preflop_infosets"]
    if not np.isfinite(data).all() or bootstrap < 1:
        raise ValueError("invalid scores or bootstrap count")
    rng = np.random.default_rng(seed_for(config["seed"], "scaling_bootstrap", 0))
    boot = np.empty((bootstrap, len(keys)))
    for i in range(bootstrap):
        ri, ti = rng.integers(0, reps, reps), rng.integers(0, tasks, tasks)
        boot[i] = data[ri][:, :, ti].mean(axis=(0, 2))
    out = {}
    for j, (n, t) in enumerate(keys):
        d = data[:, j, :]
        out[f"{n}/{t}"] = {"mean": float(d.mean()),
                           "ci95": np.quantile(boot[:, j], [.025, .975]).tolist(),
                           "task_mean_p95": float(np.quantile(d.mean(axis=0), .95)),
                           "replicate_means": d.mean(axis=1).tolist(),
                           "mean_missing_preflop_infosets": float(missing[:, j, :].mean())}
    return {"schema": "rainman.hu_scaling_summary/1", "tasks": tasks, "replicates": reps,
            "bootstrap_draws": bootstrap, "units": "chips per hand, restricted-tree exploitability",
            "reference_mean": float(np.mean([r["reference_exploitability"] for r in records])),
            "by_boards_iterations": out,
            "environment": {"python": platform.python_version(), "numpy": np.__version__,
                            "platform": platform.platform()}}


def run(output, *, sizes=(100, 500, 1000), replicates=3, checkpoints=(2000, 10000, 30000),
        tasks=6, task_boards=3, seed=20261230, reference_iterations=100, bootstrap=2000):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    config = json.loads(json.dumps(config_for(sizes, replicates, checkpoints, tasks,
                                              task_boards, seed, reference_iterations)))
    path = output / "config.json"
    if path.exists():
        if json.loads(path.read_text(encoding="utf-8")) != config:
            raise ValueError("existing configuration differs")
    else:
        atomic_json(path, config)
    models = train(config, output)
    log = output / "tasks.jsonl"
    records = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
    if [x["task"] for x in records] != list(range(len(records))) or len(records) > tasks:
        raise ValueError("invalid task log")
    with log.open("a", encoding="utf-8") as f:
        for i in range(len(records), tasks):
            row = score_task(i, config["target_boards"][i], config, models)
            f.write(json.dumps(row, separators=(",", ":"), allow_nan=False) + "\n")
            f.flush()
            records.append(row)
            print(f"evaluated {i+1}/{tasks}", flush=True)
    summary = summarize(config, records, bootstrap)
    atomic_json(output / "summary.json", summary)
    return summary


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--output-dir", required=True, type=Path)
    p.add_argument("--sizes", nargs="+", type=int, default=[100, 500, 1000])
    p.add_argument("--checkpoints", nargs="+", type=int, default=[2000, 10000, 30000])
    p.add_argument("--replicates", type=int, default=3)
    p.add_argument("--tasks", type=int, default=6)
    p.add_argument("--task-boards", type=int, default=3)
    p.add_argument("--seed", type=int, default=20261230)
    p.add_argument("--reference-iterations", type=int, default=100)
    p.add_argument("--bootstrap", type=int, default=2000)
    a = p.parse_args()
    summary = run(a.output_dir, sizes=tuple(a.sizes), checkpoints=tuple(a.checkpoints),
                  replicates=a.replicates, tasks=a.tasks, task_boards=a.task_boards, seed=a.seed,
                  reference_iterations=a.reference_iterations, bootstrap=a.bootstrap)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
