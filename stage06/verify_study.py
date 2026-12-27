"""Validate saved study records and optionally replay with recursive metrics."""
import argparse
import json
from pathlib import Path

import numpy as np

from .metrics import quality
from .strategic_study import apply_preflop, extract_preflop, make_game, solve, summarize


def verify(directory, replay=0, retrain=0):
    directory = Path(directory)
    config = json.loads((directory / "config.json").read_text(encoding="utf-8"))
    policies = json.loads((directory / "policies.json").read_text(encoding="utf-8"))
    records = [json.loads(line) for line in (directory / "tasks.jsonl").read_text(encoding="utf-8").splitlines()]
    saved = json.loads((directory / "summary.json").read_text(encoding="utf-8"))
    summary = summarize(config, records, saved["bootstrap_draws"])
    for key in ("reference_mean", "by_training_boards"):
        if summary[key] != saved[key]:
            raise ValueError(f"summary mismatch: {key}")
    train_flops = {tuple(b[:3]) for row in config["training_boards"] for b in row}
    for boards in config["target_boards"]:
        if any(tuple(b[:3]) in train_flops for b in boards):
            raise ValueError("training and target flop overlap")
    for row in records:
        for score in row["scores"]:
            if not np.isclose(sum(score["gains"]) / 2, score["exploitability"], atol=1e-10, rtol=0):
                raise ValueError("gain normalization mismatch")
    indices = [] if replay <= 0 else sorted(set(np.linspace(0, len(records)-1,
                                                            min(replay, len(records)), dtype=int)))
    for index in indices:
        row = records[index]
        game = make_game(config["target_boards"][index])
        if game.sha256 != row["game_sha256"]:
            raise ValueError("game digest mismatch")
        reference = solve(game, config["iterations"])
        q = quality(game, reference, zero_sum=True)["exploitability"]
        if not np.isclose(q, row["reference_exploitability"], atol=1e-9, rtol=0):
            raise ValueError("reference replay mismatch")
        by_key = {(x["replicate"], x["size"]): x for x in row["scores"]}
        for policy in policies:
            p = apply_preflop(game, reference, policy["preflop"])
            q = quality(game, p, zero_sum=True)
            saved_score = by_key[policy["replicate"], policy["size"]]
            if not np.allclose(q["deviation_gains"], saved_score["gains"], atol=1e-9, rtol=0):
                raise ValueError("recursive replay mismatch")
    retrained = 0
    for row in policies[:max(0, retrain)]:
        boards = config["training_boards"][row["replicate"]][:row["size"]]
        game = make_game(boards)
        if game.sha256 != row["game_sha256"]:
            raise ValueError("training game digest mismatch")
        actual = extract_preflop(game, solve(game, config["iterations"]))
        expected = row["preflop"]
        if len(actual) != len(expected):
            raise ValueError("training policy length mismatch")
        for a, b in zip(actual, expected):
            if a[:3] != b[:3] or not np.allclose(a[3], b[3], atol=1e-10, rtol=0):
                raise ValueError("training policy replay mismatch")
        retrained += 1
    return {"tasks": len(records), "replayed_tasks": len(indices),
            "retrained_policies": retrained, "status": "verified"}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("directory", type=Path)
    p.add_argument("--replay", type=int, default=0)
    p.add_argument("--retrain", type=int, default=0)
    args = p.parse_args()
    print(json.dumps(verify(args.directory, args.replay, args.retrain)))


if __name__ == "__main__":
    main()
