"""Verify HU scaling records and optionally replay training and exact metrics."""
import argparse
import json
from pathlib import Path

import numpy as np

from .layered_metrics import LayeredMetrics
from .metrics import quality
from .sampled_hu import SampledHU
from .scaling_study import apply_rows, make_target, ranges, summarize
from .strategic_study import seed_for, solve


def verify(directory, replay=False, retrain=False):
    directory = Path(directory)
    config = json.loads((directory / "config.json").read_text())
    saved = json.loads((directory / "summary.json").read_text())
    records = [json.loads(x) for x in (directory / "tasks.jsonl").read_text().splitlines()]
    summary = summarize(config, records, saved["bootstrap_draws"])
    for key in ("reference_mean", "by_boards_iterations"):
        if summary[key] != saved[key]:
            raise ValueError(f"summary mismatch: {key}")
    banned = {tuple(b[:3]) for row in config["training_boards"] for b in row}
    if any(tuple(b[:3]) in banned for row in config["target_boards"] for b in row):
        raise ValueError("training/target flop overlap")
    for row in records:
        for score in row["scores"]:
            if not np.isclose(sum(score["gains"])/2, score["exploitability"], atol=1e-9, rtol=0):
                raise ValueError("gain mismatch")
    first = json.loads((directory / "models" / f"rep0_n{config['sizes'][0]}.json").read_text())
    if retrain:
        size = config["sizes"][0]
        solver = SampledHU(ranges(), config["training_boards"][0][:size],
                           seed=seed_for(config["seed"], f"scaling_solver_{size}", 0))
        checkpoint = first["checkpoints"][0]
        for _ in range(checkpoint["iterations"]):
            solver.step()
        actual, expected = solver.preflop_rows(), checkpoint["preflop"]
        if len(actual) != len(expected):
            raise ValueError("retrained policy length mismatch")
        for a, b in zip(actual, expected):
            if a[:3] != b[:3] or not np.allclose(a[3], b[3], atol=1e-10, rtol=0):
                raise ValueError("retrained policy mismatch")
        if len(solver.seen_boards) != checkpoint["visited_boards"]:
            raise ValueError("visited board count mismatch")
        solver.clear_caches()
    if replay:
        game = make_target(config["target_boards"][0])
        if game.sha256 != records[0]["game_sha256"]:
            raise ValueError("target digest mismatch")
        reference = solve(game, config["reference_iterations"])
        policy, _, _ = apply_rows(game, reference, first["checkpoints"][0]["preflop"])
        q = quality(game, policy, zero_sum=True)
        row = next(s for s in records[0]["scores"]
                   if (s["replicate"], s["boards"], s["iterations"]) ==
                   (0, first["boards"], first["checkpoints"][0]["iterations"]))
        if not np.allclose(q["deviation_gains"], row["gains"], atol=1e-8, rtol=0):
            raise ValueError("recursive best response mismatch")
    return {"tasks": len(records), "replayed": bool(replay), "retrained": bool(retrain),
            "status": "verified"}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("directory", type=Path)
    p.add_argument("--replay", action="store_true")
    p.add_argument("--retrain", action="store_true")
    a = p.parse_args()
    print(json.dumps(verify(a.directory, a.replay, a.retrain)))


if __name__ == "__main__":
    main()
