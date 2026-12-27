"""Controlled HU training and public-board transfer study."""
import argparse
import gc
import json
from pathlib import Path
import platform
import random
import time

import numpy as np

from .cards import DECK, joint_ranges, parse
from .cpu import Solver
from .game import compile_game
from .layered_metrics import LayeredMetrics
from .preflop import build
from .sampled_hu import SampledHU
from .scaling_study import RANGES, apply_rows
from .strategic import StrategicHU
from .strategic_study import atomic_json, extract_preflop, seed_for

HANDS = (
    RANGES[0] + ("KdQd", "JhTh", "8s8d", "7s7h", "QsJs", "QdQh", "JcJd",
                 "TcTh", "9c9d", "6s6h", "AcJc", "KcJc"),
    RANGES[1] + ("AsQs", "KhQh", "7c7d", "6c6d", "KsQs", "AdJd", "AcKc",
                 "AhKh", "TsTh", "9s9h", "8c8d", "5c5d"),
)


def ranges(n):
    if not 1 <= n <= min(map(len, HANDS)):
        raise ValueError("invalid range size")
    return [{parse(h): 1.0 for h in row[:n]} for row in HANDS]


def draw_boards(seed, count, deals, banned=()):
    """Uniform full-deck runouts, conditioned on coverage of every deal."""
    rng = random.Random(seed)
    banned = set(banned)
    while True:
        boards, seen = [], set()
        while len(boards) < count:
            raw = tuple(rng.sample(DECK, 5))
            board = tuple(sorted(raw[:3])) + raw[3:]
            if board[:3] in banned or board in seen:
                continue
            boards.append(board)
            seen.add(board)
        if all(any(not set(a + b).intersection(board) for board in boards)
               for a, b in deals):
            return boards


def configuration(seed=20261231, widths=(4, 8, 16), sizes=(3, 6), reps=2,
                  checkpoints=(2000, 10000, 30000), reference_iterations=500,
                  tasks=3, task_boards=3):
    if (not widths or not sizes or not checkpoints or min(*widths, *sizes, *checkpoints,
            reps, reference_iterations, tasks, task_boards) < 1
            or list(widths) != sorted(set(widths)) or list(sizes) != sorted(set(sizes))
            or list(checkpoints) != sorted(set(checkpoints))):
        raise ValueError("positive increasing sizes and counts required")
    deals = tuple(joint_ranges(ranges(max(widths))))
    training = []
    for r in range(reps):
        # Every nested prefix must cover every private deal.
        attempt = 0
        while True:
            boards = draw_boards(seed_for(seed, "separation_train", r * 10000 + attempt),
                                 max(sizes), deals)
            if all(any(not set(a+b).intersection(board) for board in boards[:min(sizes)])
                   for a, b in deals):
                training.append(boards)
                break
            attempt += 1
    banned = {b[:3] for row in training for b in row}
    targets = [draw_boards(seed_for(seed, "separation_target", t), task_boards, deals, banned)
               for t in range(tasks)]
    return json.loads(json.dumps({
        "schema": "rainman.hu_error_separation/1", "seed": seed, "widths": widths,
        "sizes": sizes, "replicates": reps, "checkpoints": checkpoints,
        "reference_iterations": reference_iterations, "tasks": tasks, "task_boards": task_boards,
        "hands": [row[:max(widths)] for row in HANDS], "training_boards": training, "target_boards": targets,
        "stacks": [100, 100], "blinds": [5, 10], "open_to": [25],
        "max_preflop_raises": 1, "pot_bets": ["1/2", "1"], "max_postflop_bets": 1,
        "chance": "weighted compatible private deal, uniform compatible listed runout",
        "sampling": "full-deck runouts conditioned on coverage of widest range; nested prefixes",
        "reference": "full-tree alternating CFR+; finite iteration reference",
        "training": "external-sampling MCCFR, vanilla regret matching",
        "evaluation": "exact BR in each compiled restricted game; target postflop fixed to target CFR+"
    }))


def make_game(n, boards, stacks=(100, 100)):
    continuation = StrategicHU(boards, big_blind=10, pot_fractions=("1/2", "1"), max_bets=1)
    return compile_game(build(tuple(stacks), ranges(n), continuation, small_blind=5, big_blind=10,
                              open_to=(25,), max_raises=1, max_nodes=3000000), constant_sum=0)


def reference(game, iterations):
    solver = Solver(game)
    for _ in range(iterations):
        solver.step()
    return solver.average()


def quality(metric, policy):
    q = metric.quality(policy, zero_sum=True)
    return {"exploitability": q["exploitability"], "gains": q["deviation_gains"]}


def fit_one(config, width, rep, size):
    started = time.perf_counter()
    boards = config["training_boards"][rep][:size]
    game = make_game(width, boards, config["stacks"])
    metric = LayeredMetrics(game)
    ref = reference(game, config["reference_iterations"])
    row = {"width": width, "replicate": rep, "boards": size, "game_sha256": game.sha256,
           "nodes": len(game.owner), "reference": quality(metric, ref),
           "reference_preflop": extract_preflop(game, ref), "checkpoints": []}
    solver = SampledHU(ranges(width), boards, stacks=tuple(config["stacks"]),
                       seed=seed_for(config["seed"], f"separation_solver_{width}_{size}", rep))
    try:
        for i in range(1, max(config["checkpoints"]) + 1):
            solver.step()
            if i in config["checkpoints"]:
                row["checkpoints"].append({"iterations": i, "source": quality(metric, solver.policy_for(game)),
                    "preflop": solver.preflop_rows(), "infosets": len(solver.entries),
                    "visited_boards": len(solver.seen_boards), "deal_draws": solver.deal_draws,
                    "seconds": time.perf_counter() - started})
    finally:
        solver.clear_caches()
    row["seconds"] = time.perf_counter() - started
    return row


def score_target(config, width, index, models):
    started = time.perf_counter()
    game = make_game(width, config["target_boards"][index], config["stacks"])
    metric = LayeredMetrics(game)
    ref = reference(game, config["reference_iterations"])
    result = {"width": width, "task": index, "game_sha256": game.sha256,
              "nodes": len(game.owner), "reference": quality(metric, ref), "scores": []}
    for model in models:
        if model["width"] != width:
            continue
        p, missing, total = apply_rows(game, ref, model["reference_preflop"])
        if missing:
            raise ValueError("reference preflop information sets missing")
        exact = quality(metric, p)["exploitability"]
        for checkpoint in model["checkpoints"]:
            p, missing, _ = apply_rows(game, ref, checkpoint["preflop"])
            sampled = quality(metric, p)["exploitability"]
            result["scores"].append({"replicate": model["replicate"], "boards": model["boards"],
                "iterations": checkpoint["iterations"], "source_reference_transfer": exact,
                "sampled_transfer": sampled, "paired_training_delta": sampled - exact,
                "missing_preflop_infosets": missing, "preflop_infosets": total})
    result["seconds"] = time.perf_counter() - started
    return result


def summarize(config, models, targets):
    expected_models = {(w, r, n) for w in config["widths"]
                       for r in range(config["replicates"]) for n in config["sizes"]}
    expected_targets = {(w, t) for w in config["widths"] for t in range(config["tasks"])}
    if (len(models) != len(expected_models) or
        {(m["width"], m["replicate"], m["boards"]) for m in models} != expected_models or
        len(targets) != len(expected_targets) or
        {(t["width"], t["task"]) for t in targets} != expected_targets):
        raise ValueError("incomplete study")
    summary = {}
    for w in config["widths"]:
        for n in config["sizes"]:
            group = [m for m in models if m["width"] == w and m["boards"] == n]
            for step in config["checkpoints"]:
                source = [next(c for c in m["checkpoints"] if c["iterations"] == step)
                          ["source"]["exploitability"] for m in group]
                reference_source = [m["reference"]["exploitability"] for m in group]
                scores = [s for t in targets if t["width"] == w for s in t["scores"]
                          if s["boards"] == n and s["iterations"] == step]
                if len(scores) != config["replicates"] * config["tasks"]:
                    raise ValueError("incomplete scores")
                target_ref = [t["reference"]["exploitability"] for t in targets if t["width"] == w]
                oracle = np.array([s["source_reference_transfer"] for s in scores])
                sampled = np.array([s["sampled_transfer"] for s in scores])
                delta = sampled - oracle
                summary[f"{w}/{n}/{step}"] = {
                    "source_mccfr": float(np.mean(source)),
                    "source_cfr_reference": float(np.mean(reference_source)),
                    "source_reference_replicates": reference_source,
                    "source_mccfr_replicates": source,
                    "target_cfr_reference": float(np.mean(target_ref)),
                    "source_reference_transfer": float(oracle.mean()),
                    "sampled_transfer": float(sampled.mean()),
                    "paired_training_delta": float(delta.mean()),
                    "paired_training_delta_range": [float(delta.min()), float(delta.max())],
                    "board_transfer_gap": float(oracle.mean() - np.mean(target_ref)),
                    "missing_preflop_max": max(s["missing_preflop_infosets"] for s in scores)}
    return {"schema": "rainman.hu_error_separation_summary/1", "units": "chips per hand",
            "environment": {"python": platform.python_version(), "numpy": np.__version__,
                            "platform": platform.platform()}, "by_width_boards_iterations": summary}


def run(output, config=None):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    config = configuration() if config is None else config
    path = output / "config.json"
    if path.exists():
        if json.loads(path.read_text()) != config:
            raise ValueError("configuration differs")
    else:
        atomic_json(path, config)
    directory = output / "models"
    directory.mkdir(exist_ok=True)
    models = []
    for w in config["widths"]:
        for r in range(config["replicates"]):
            for n in config["sizes"]:
                p = directory / f"w{w}_r{r}_n{n}.json"
                if p.exists():
                    row = json.loads(p.read_text())
                else:
                    row = fit_one(config, w, r, n)
                    atomic_json(p, row)
                    print(f"fit {w}/{r}/{n} nodes={row['nodes']} seconds={row['seconds']:.1f}", flush=True)
                models.append(row)
                gc.collect()
    directory = output / "targets"
    directory.mkdir(exist_ok=True)
    targets = []
    for w in config["widths"]:
        for t in range(config["tasks"]):
            p = directory / f"w{w}_t{t}.json"
            if p.exists():
                row = json.loads(p.read_text())
            else:
                row = score_target(config, w, t, models)
                atomic_json(p, row)
                print(f"target {w}/{t} seconds={row['seconds']:.1f}", flush=True)
            targets.append(row)
            gc.collect()
    atomic_json(output / "summary.json", summarize(config, models, targets))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default=None)
    parser.add_argument("--wide", action="store_true", help="24-hand, three-board extension")
    args = parser.parse_args()
    if args.wide:
        run(args.output or "stage06/data/error_separation_wide_v1",
            configuration(seed=20261301, widths=(24,), sizes=(3,)))
    else:
        run(args.output or "stage06/data/error_separation_v1")
