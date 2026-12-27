"""Resumable crossed study of HU preflop transfer across public task samples."""
import argparse
import gc
import hashlib
import json
import os
from pathlib import Path
import platform
import random
import time

import numpy as np

from .cards import DECK, parse
from .cpu import Solver
from .game import compile_game
from .layered_metrics import LayeredMetrics
from .preflop import build
from .strategic import StrategicHU

RANGES = (("AsKs", "AhAd"), ("QcQd", "JhTh"))


def seed_for(seed, namespace, index):
    data = f"{seed}:{namespace}:{index}".encode()
    return int.from_bytes(hashlib.sha256(data).digest()[:8], "big")


def sample_boards(seed, count, excluded_flops=()):
    dead = {c for row in RANGES for h in row for c in parse(h)}
    deck = [c for c in DECK if c not in dead]
    excluded = set(excluded_flops)
    rng = random.Random(seed)
    boards, seen = [], set()
    while len(boards) < count:
        raw = tuple(rng.sample(deck, 5))
        board = tuple(sorted(raw[:3])) + raw[3:]
        if board[:3] in excluded or board in seen:
            continue
        seen.add(board)
        boards.append(board)
    return boards


def make_game(boards):
    ranges = [{parse(h): 1 for h in row} for row in RANGES]
    continuation = StrategicHU(boards, big_blind=10, pot_fractions=("1/2", "1"),
                               max_bets=1)
    return compile_game(build((100, 100), ranges, continuation, small_blind=5,
                              big_blind=10, open_to=(25,), max_raises=1,
                              max_nodes=500000), constant_sum=0)


def solve(game, iterations):
    solver = Solver(game)
    for _ in range(iterations):
        solver.step()
    return solver.average()


def extract_preflop(game, policy):
    rows = []
    for i, (player, key) in enumerate(game.keys):
        if "board:" in key:
            continue
        a, b = game.info_offsets[i:i+2]
        rows.append([player, key, list(game.actions[i]), policy[a:b].tolist()])
    return rows


def apply_preflop(game, policy, rows):
    lookup = {(p, k): (actions, probabilities) for p, k, actions, probabilities in rows}
    out = policy.copy()
    for i, key in enumerate(game.keys):
        if "board:" in key[1]:
            continue
        actions, probs = lookup[key]
        if list(game.actions[i]) != actions:
            raise ValueError("preflop actions differ")
        a, b = game.info_offsets[i:i+2]
        out[a:b] = probs
    from .metrics import check_policy
    check_policy(game, out)
    return out


def atomic_json(path, obj):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                   encoding="utf-8")
    os.replace(tmp, path)


def config_for(tasks, replicates, sizes, iterations, seed, task_boards):
    if not sizes or min(tasks, replicates, iterations, task_boards, *sizes) < 1 or sorted(set(sizes)) != list(sizes):
        raise ValueError("positive counts and increasing distinct sizes required")
    training = [sample_boards(seed_for(seed, "train", r), max(sizes))
                for r in range(replicates)]
    heldout = {b[:3] for row in training for b in row}
    targets = [sample_boards(seed_for(seed, "task", t), task_boards, heldout)
               for t in range(tasks)]
    return {"schema": "rainman.strategic_study/1", "tasks": tasks, "replicates": replicates,
            "sizes": list(sizes), "iterations": iterations, "seed": seed,
            "task_boards": task_boards, "ranges": RANGES, "training_boards": training,
            "target_boards": targets, "stacks": [100, 100], "blinds": [5, 10],
            "open_to": [25], "max_raises": 1, "pot_fractions": ["1/2", "1"],
            "max_postflop_bets": 1,
            "sampling": "uniform ordered boards from deck excluding fixture hands; "
                        "unique runouts within each set; target flops exclude all training flops",
            "evaluation": "exact best responses in each restricted target tree; "
                          "all profiles share target-trained postflop policy"}


def fit(config, output):
    path = output / "policies.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    rows = []
    for r, boards in enumerate(config["training_boards"]):
        for n in config["sizes"]:
            t0 = time.perf_counter()
            game = make_game(boards[:n])
            policy = solve(game, config["iterations"])
            rows.append({"replicate": r, "size": n, "game_sha256": game.sha256,
                         "nodes": len(game.owner), "seconds": time.perf_counter()-t0,
                         "preflop": extract_preflop(game, policy)})
            print(f"trained replicate={r} boards={n} nodes={len(game.owner)}", flush=True)
            del game, policy
            gc.collect()
    atomic_json(path, rows)
    return rows


def score_task(index, boards, policies, iterations):
    t0 = time.perf_counter()
    game = make_game(boards)
    reference = solve(game, iterations)
    metric = LayeredMetrics(game)
    ref = metric.quality(reference, zero_sum=True)["exploitability"]
    scores = []
    for row in policies:
        p = apply_preflop(game, reference, row["preflop"])
        q = metric.quality(p, zero_sum=True)
        scores.append({"replicate": row["replicate"], "size": row["size"],
                       "exploitability": q["exploitability"], "gains": q["deviation_gains"]})
    return {"task": index, "game_sha256": game.sha256, "nodes": len(game.owner),
            "reference_exploitability": ref, "scores": scores,
            "seconds": time.perf_counter()-t0}


def summarize(config, records, bootstrap=2000):
    if len(records) != config["tasks"]:
        raise ValueError("complete task set required")
    sizes, reps, tasks = config["sizes"], config["replicates"], config["tasks"]
    data = np.empty((reps, len(sizes), tasks))
    ref = []
    expected = {(r, n) for r in range(reps) for n in sizes}
    if {row["task"] for row in records} != set(range(tasks)) or bootstrap < 1:
        raise ValueError("invalid tasks or bootstrap count")
    for record in records:
        ref.append(record["reference_exploitability"])
        found = [(row["replicate"], row["size"]) for row in record["scores"]]
        if len(found) != len(expected) or set(found) != expected:
            raise ValueError("missing or duplicate scores")
        for row in record["scores"]:
            value = row["exploitability"]
            if not np.isfinite(value):
                raise ValueError("nonfinite score")
            data[row["replicate"], sizes.index(row["size"]), record["task"]] = value
    rng = np.random.default_rng(seed_for(config["seed"], "bootstrap", 0))
    boot = np.empty((bootstrap, len(sizes)))
    for i in range(bootstrap):
        ri = rng.integers(0, reps, reps)
        ti = rng.integers(0, tasks, tasks)
        boot[i] = data[ri][:, :, ti].mean(axis=(0, 2))
    def interval(a):
        return np.quantile(a, [.025, .975]).tolist()
    out = {}
    for j, n in enumerate(sizes):
        d = data[:, j, :]
        delta = d - data[:, 0, :]
        out[str(n)] = {"mean": float(d.mean()), "mean_ci95": interval(boot[:, j]),
                       "task_mean_sd": float(d.mean(axis=0).std(ddof=1)) if tasks > 1 else None,
                       "task_mean_quantiles_50_90_95": np.quantile(d.mean(axis=0), [.5, .9, .95]).tolist(),
                       "replicate_means": d.mean(axis=1).tolist(),
                       "paired_change_vs_smallest": float(delta.mean()),
                       "paired_change_ci95": interval(boot[:, j] - boot[:, 0])}
    return {"schema": "rainman.strategic_study_summary/1", "tasks": tasks, "replicates": reps,
            "bootstrap_draws": bootstrap, "bootstrap": "crossed resampling of training replicates and tasks",
            "units": "chips per hand, restricted-tree exploitability",
            "reference_mean": float(np.mean(ref)), "by_training_boards": out}


def run(output, *, tasks=200, replicates=5, sizes=(3, 12, 36), iterations=100,
        seed=20261228, task_boards=3, bootstrap=2000):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    config = config_for(tasks, replicates, sizes, iterations, seed, task_boards)
    # Canonicalize tuples to JSON lists for resume comparison.
    config = json.loads(json.dumps(config))
    manifest = output / "config.json"
    if manifest.exists():
        if json.loads(manifest.read_text(encoding="utf-8")) != config:
            raise ValueError("existing study configuration differs")
    else:
        atomic_json(manifest, config)
    policies = fit(config, output)
    log = output / "tasks.jsonl"
    records = []
    if log.exists():
        for line in log.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            if row["task"] != len(records):
                raise ValueError("task log is out of sequence")
            records.append(row)
    if len(records) > tasks:
        raise ValueError("task log exceeds configured task count")
    with log.open("a", encoding="utf-8") as f:
        for index in range(len(records), tasks):
            row = score_task(index, config["target_boards"][index], policies, iterations)
            f.write(json.dumps(row, allow_nan=False, separators=(",", ":")) + "\n")
            f.flush()
            records.append(row)
            if (index + 1) % 10 == 0 or index + 1 == tasks:
                print(f"evaluated {index+1}/{tasks}", flush=True)
    summary = summarize(config, records, bootstrap)
    summary["environment"] = {"python": platform.python_version(), "numpy": np.__version__,
                              "platform": platform.platform()}
    atomic_json(output / "summary.json", summary)
    return summary


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--output-dir", type=Path, required=True)
    p.add_argument("--tasks", type=int, default=200)
    p.add_argument("--replicates", type=int, default=5)
    p.add_argument("--sizes", type=int, nargs="+", default=[3, 12, 36])
    p.add_argument("--iterations", type=int, default=100)
    p.add_argument("--seed", type=int, default=20261228)
    p.add_argument("--task-boards", type=int, default=3)
    p.add_argument("--bootstrap", type=int, default=2000)
    a = p.parse_args()
    result = run(a.output_dir, tasks=a.tasks, replicates=a.replicates, sizes=tuple(a.sizes),
                 iterations=a.iterations, seed=a.seed, task_boards=a.task_boards,
                 bootstrap=a.bootstrap)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
