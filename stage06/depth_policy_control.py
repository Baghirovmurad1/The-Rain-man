"""Current versus average strategies on a smaller matched depth control."""
import argparse
import gc
import json
from pathlib import Path

from .cpu import Solver
from .depth_study import depth_config, study_config
from .error_separation import make_game, quality, ranges
from .layered_metrics import LayeredMetrics
from .sampled_hu import SampledHU
from .strategic_study import atomic_json, seed_for


def run(output):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    study = study_config()
    base = study["base"]
    config = {"schema": "rainman.hu_depth_policy_control/1", "width": 4,
              "depths_bb": study["depths_bb"], "boards": base["training_boards"][0],
              "checkpoints": base["checkpoints"], "reference_iterations": base["reference_iterations"],
              "seed": seed_for(base["seed"], "depth_current_control", 0),
              "big_blind": study["big_blind"]}
    manifest = output / "config.json"
    if manifest.exists() and json.loads(manifest.read_text()) != config:
        raise ValueError("configuration differs")
    if not manifest.exists():
        atomic_json(manifest, config)
    rows = []
    for depth in config["depths_bb"]:
        path = output / f"bb{depth}.json"
        if path.exists():
            rows.append(json.loads(path.read_text()))
            continue
        stack = depth_config(study, depth)["stacks"]
        game = make_game(config["width"], config["boards"], stack)
        metric = LayeredMetrics(game)
        full = Solver(game)
        for _ in range(config["reference_iterations"]):
            full.step()
        row = {"depth_bb": depth, "game_sha256": game.sha256, "nodes": len(game.owner),
               "cfr_plus": {"average": quality(metric, full.average()),
                            "current": quality(metric, full.current())}, "mccfr": []}
        del full
        solver = SampledHU(ranges(config["width"]), config["boards"], stacks=tuple(stack),
                           seed=config["seed"])
        try:
            for i in range(1, max(config["checkpoints"]) + 1):
                solver.step()
                if i in config["checkpoints"]:
                    row["mccfr"].append({"iterations": i,
                        "average": quality(metric, solver.policy_for(game)),
                        "current": quality(metric, solver.current_policy_for(game))})
        finally:
            solver.clear_caches()
        atomic_json(path, row)
        rows.append(row)
        del game, metric, solver
        gc.collect()
        print(f"control {depth} bb", flush=True)
    atomic_json(output / "summary.json", {"schema": "rainman.hu_depth_policy_results/1",
                "units": "chips per hand", "rows": rows})


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--output", default="stage06/data/depth_policy_control_v1")
    run(p.parse_args().output)
