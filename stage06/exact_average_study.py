"""Paired diagnostic of sampled versus exact preflop averaging."""
import argparse
import hashlib
import json
from pathlib import Path
import time

import numpy as np

from .exact_preflop_average import ExactPreflopAverageHU
from .scaling_study import ranges, score_task
from .strategic_study import atomic_json, seed_for


def run(source, output):
    source, output = Path(source), Path(output)
    output.mkdir(parents=True, exist_ok=True)
    config = json.loads((source / "config.json").read_text())
    size = max(config["sizes"])
    manifest = {"schema": "rainman.exact_preflop_average_study/1",
                "source_config_sha256": hashlib.sha256(
                    (source / "config.json").read_bytes()).hexdigest(),
                "boards": size, "comparison": "same seeds and sampled regret updates",
                "source_tasks": config["tasks"], "checkpoints": config["checkpoints"]}
    path = output / "manifest.json"
    if path.exists():
        if json.loads(path.read_text()) != manifest:
            raise ValueError("source study differs")
    else:
        atomic_json(path, manifest)
    models = []
    model_dir = output / "models"
    model_dir.mkdir(exist_ok=True)
    for r, boards in enumerate(config["training_boards"]):
        p = model_dir / f"rep{r}.json"
        if p.exists():
            models.append(json.loads(p.read_text()))
            continue
        start = time.perf_counter()
        solver = ExactPreflopAverageHU(ranges(), boards[:size],
                                       seed=seed_for(config["seed"], f"scaling_solver_{size}", r))
        checkpoints = []
        for step in range(1, max(config["checkpoints"])+1):
            solver.step()
            if step in config["checkpoints"]:
                checkpoints.append({"iterations": step, "infosets": len(solver.entries),
                                    "visited_boards": len(solver.seen_boards),
                                    "seconds": time.perf_counter()-start,
                                    "preflop": solver.preflop_rows()})
        row = {"replicate": r, "boards": size, "checkpoints": checkpoints}
        atomic_json(p, row)
        models.append(row)
        solver.clear_caches()
        print(f"trained exact average replicate={r}", flush=True)
    log = output / "tasks.jsonl"
    records = [json.loads(x) for x in log.read_text().splitlines()] if log.exists() else []
    if [x["task"] for x in records] != list(range(len(records))) or len(records) > config["tasks"]:
        raise ValueError("invalid task log")
    with log.open("a") as f:
        for i in range(len(records), config["tasks"]):
            row = score_task(i, config["target_boards"][i], config, models)
            f.write(json.dumps(row, separators=(",", ":"), allow_nan=False) + "\n")
            f.flush()
            records.append(row)
            print(f"evaluated {i+1}/{config['tasks']}", flush=True)
    original = [json.loads(x) for x in (source / "tasks.jsonl").read_text().splitlines()]
    reps, tasks, steps = config["replicates"], config["tasks"], config["checkpoints"]
    if len(original) != tasks or len(records) != tasks:
        raise ValueError("incomplete paired study")
    if any(a["game_sha256"] != b["game_sha256"] for a, b in zip(records, original)):
        raise ValueError("target games differ")
    delta = np.empty((reps, len(steps), tasks))
    means = np.empty_like(delta)
    for t, (a, b) in enumerate(zip(records, original)):
        prior = {(x["replicate"], x["iterations"]): x["exploitability"]
                 for x in b["scores"] if x["boards"] == size}
        for x in a["scores"]:
            r, j = x["replicate"], steps.index(x["iterations"])
            means[r, j, t] = x["exploitability"]
            delta[r, j, t] = x["exploitability"] - prior[r, x["iterations"]]
    rng = np.random.default_rng(seed_for(config["seed"], "exact_average_paired", 0))
    boot = np.empty((2000, len(steps)))
    for i in range(len(boot)):
        ri, ti = rng.integers(0, reps, reps), rng.integers(0, tasks, tasks)
        boot[i] = delta[ri][:, :, ti].mean(axis=(0, 2))
    result = {"schema": "rainman.exact_preflop_average_summary/1",
              "bootstrap_draws": len(boot), "boards": size,
              "by_iterations": {str(step): {
                  "exact_average_mean": float(means[:, j].mean()),
                  "paired_change_vs_sampled_average": float(delta[:, j].mean()),
                  "paired_ci95": np.quantile(boot[:, j], [.025, .975]).tolist()}
                  for j, step in enumerate(steps)}}
    atomic_json(output / "summary.json", result)
    return result


def main():
    p = argparse.ArgumentParser()
    p.add_argument("source", type=Path)
    p.add_argument("output", type=Path)
    a = p.parse_args()
    print(json.dumps(run(a.source, a.output), indent=2))


if __name__ == "__main__":
    main()
