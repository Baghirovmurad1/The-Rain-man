"""Paired stack-depth study on identical private ranges and public runouts."""
import argparse
import json
from pathlib import Path
import platform
import time

import numpy as np

from .error_separation import configuration, run
from .error_separation_analysis import analyze
from .strategic_study import atomic_json, seed_for

DEPTHS = (10, 25, 50, 100)


def study_config():
    base = configuration(seed=20261302, widths=(16,), sizes=(3,), reps=3,
                         tasks=4, task_boards=3)
    return {"schema": "rainman.hu_depth_study/1", "depths_bb": list(DEPTHS),
            "big_blind": 10, "base": base,
            "design": "same private ranges, training runouts and held-out runouts at every depth",
            "action_abstraction": "one preflop raise to 25 or all-in; one half-pot or pot bet or all-in per postflop street",
            "units": "exploitability in chips per hand and big blinds per hand"}


def depth_config(study, depth):
    if depth not in study["depths_bb"]:
        raise ValueError("unknown depth")
    base = dict(study["base"])
    base["stacks"] = [depth * study["big_blind"]] * 2
    return base


def paired_analysis(study, directories, draws=5000):
    if draws < 1 or set(directories) != set(study["depths_bb"]):
        raise ValueError("complete depths and positive draw count required")
    base = study["base"]
    nr, nt = base["replicates"], base["tasks"]
    rng = np.random.default_rng(seed_for(base["seed"], "depth_bootstrap", 0))
    ri = rng.integers(0, nr, (draws, nr))
    ti = rng.integers(0, nt, (draws, nt))

    def stats(a):
        a = np.asarray(a, dtype=float)
        if a.shape != (nr, nt) or not np.isfinite(a).all():
            raise ValueError("invalid observations")
        boot = a[ri[:, :, None], ti[:, None, :]].mean(axis=(1, 2))
        return {"mean": float(a.mean()), "ci95": np.quantile(boot, [.025, .975]).tolist(),
                "replicate_means": a.mean(axis=1).tolist()}

    results, arrays = {}, {}
    for depth in study["depths_bb"]:
        directory = Path(directories[depth])
        config = json.loads((directory / "config.json").read_text())
        if config != depth_config(study, depth):
            raise ValueError("depth configuration mismatch")
        models = [json.loads(p.read_text()) for p in sorted((directory / "models").glob("*.json"))]
        targets = [json.loads(p.read_text()) for p in sorted((directory / "targets").glob("*.json"))]
        analyze(config, models, targets, draws=1)
        ms = {m["replicate"]: m for m in models}
        ts = {t["task"]: t for t in targets}
        results[str(depth)] = {}
        for step in base["checkpoints"]:
            a = {k: np.empty((nr, nt)) for k in ("source_mccfr", "source_reference",
                 "target_reference", "source_reference_transfer", "sampled_transfer")}
            for r in range(nr):
                cp = next(c for c in ms[r]["checkpoints"] if c["iterations"] == step)
                for t in range(nt):
                    score = next(s for s in ts[t]["scores"] if s["replicate"] == r
                                 and s["iterations"] == step and s["boards"] == base["sizes"][0])
                    vals = (cp["source"]["exploitability"], ms[r]["reference"]["exploitability"],
                            ts[t]["reference"]["exploitability"], score["source_reference_transfer"],
                            score["sampled_transfer"])
                    for k, v in zip(a, vals):
                        a[k][r, t] = v
            a["board_transfer_gap"] = a["source_reference_transfer"] - a["target_reference"]
            a["paired_training_delta"] = a["sampled_transfer"] - a["source_reference_transfer"]
            arrays[depth, step] = a
            results[str(depth)][str(step)] = {k: {"chips": stats(v),
                "bb": stats(v / study["big_blind"])} for k, v in a.items()}
    contrasts = {}
    first = study["depths_bb"][0]
    for depth in study["depths_bb"][1:]:
        contrasts[f"{depth}-{first}"] = {}
        for step in base["checkpoints"]:
            a, b = arrays[depth, step], arrays[first, step]
            contrasts[f"{depth}-{first}"][str(step)] = {
                k: {"chips": stats(a[k] - b[k]),
                    "bb": stats((a[k] - b[k]) / study["big_blind"])} for k in a}
    return {"schema": "rainman.hu_depth_analysis/1", "bootstrap_draws": draws,
            "intervals": "exploratory paired crossed bootstrap over replicates and target tasks",
            "by_depth_iterations": results, "paired_vs_shallow": contrasts,
            "environment": {"python": platform.python_version(), "numpy": np.__version__}}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("stage06/data/depth_study_v1"))
    parser.add_argument("--analyze-only", action="store_true")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    study = study_config()
    manifest = args.output / "config.json"
    if manifest.exists():
        if json.loads(manifest.read_text()) != study:
            raise ValueError("study configuration differs")
    else:
        atomic_json(manifest, study)
    dirs = {d: args.output / f"bb{d}" for d in study["depths_bb"]}
    if not args.analyze_only:
        for d, directory in dirs.items():
            print(f"depth {d} bb", flush=True)
            run(directory, depth_config(study, d))
    atomic_json(args.output / "analysis.json", paired_analysis(study, dirs))


if __name__ == "__main__":
    main()
