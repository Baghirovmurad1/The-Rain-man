"""Paired crossed-bootstrap comparisons for a completed scaling study."""
import argparse
import json
from pathlib import Path

import numpy as np

from .strategic_study import atomic_json, seed_for


def analyze(config, records, draws=2000):
    sizes, steps, reps, tasks = (config["sizes"], config["checkpoints"],
                                config["replicates"], config["tasks"])
    if draws < 1 or len(records) != tasks:
        raise ValueError("complete study and positive bootstrap count required")
    data = np.full((reps, len(sizes), len(steps), tasks), np.nan)
    for row in records:
        for x in row["scores"]:
            data[x["replicate"], sizes.index(x["boards"]), steps.index(x["iterations"]),
                 row["task"]] = x["exploitability"]
    if not np.isfinite(data).all():
        raise ValueError("incomplete study")
    rng = np.random.default_rng(seed_for(config["seed"], "scaling_paired", 0))
    boot = np.empty((draws, len(sizes), len(steps)))
    for i in range(draws):
        ri, ti = rng.integers(0, reps, reps), rng.integers(0, tasks, tasks)
        boot[i] = data[ri][:, :, :, ti].mean(axis=(0, 3))
    def difference(a, b, ba, bb):
        delta = a-b
        return {"mean_change": float(delta.mean()),
                "ci95": np.quantile(ba-bb, [.025, .975]).tolist(),
                "replicate_changes": delta.mean(axis=1).tolist()}
    by_size, by_step = {}, {}
    for i, n in enumerate(sizes):
        for j, step in enumerate(steps):
            if i:
                by_size[f"{n}-{sizes[i-1]}@{step}"] = difference(
                    data[:, i, j], data[:, i-1, j], boot[:, i, j], boot[:, i-1, j])
            if j:
                by_step[f"{step}-{steps[j-1]}@{n}"] = difference(
                    data[:, i, j], data[:, i, j-1], boot[:, i, j], boot[:, i, j-1])
    return {"schema": "rainman.hu_scaling_paired/1", "bootstrap_draws": draws,
            "units": "chips per hand; negative change means lower exploitability",
            "adjacent_board_sizes": by_size, "adjacent_iterations": by_step}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("directory", type=Path)
    p.add_argument("--draws", type=int, default=2000)
    args = p.parse_args()
    c = json.loads((args.directory / "config.json").read_text())
    rows = [json.loads(x) for x in (args.directory / "tasks.jsonl").read_text().splitlines()]
    result = analyze(c, rows, args.draws)
    atomic_json(args.directory / "paired_analysis.json", result)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
