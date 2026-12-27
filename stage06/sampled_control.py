"""Small exact-tree convergence control for the sampled HU solver."""
import argparse
import json
from pathlib import Path
import time

from .cards import parse
from .game import compile_game
from .layered_metrics import LayeredMetrics
from .preflop import build
from .sampled_hu import SampledHU
from .strategic import StrategicHU
from .strategic_study import solve


def run():
    ranges = [{parse("AsKs"): 1, parse("AhAd"): 1},
              {parse("QcQd"): 1, parse("JhTh"): 1}]
    boards = [parse("2c3d4h5s6c"), parse("Qh9h8c7d2s")]
    game = compile_game(build((100, 100), ranges,
                              StrategicHU(boards, big_blind=10, pot_fractions=("1/2", "1")),
                              small_blind=5, big_blind=10, open_to=(25,), max_raises=1),
                        constant_sum=0)
    metrics = LayeredMetrics(game)
    reference = metrics.quality(solve(game, 100), zero_sum=True)["exploitability"]
    rows = []
    for seed in (13, 29, 47):
        solver = SampledHU(ranges, boards, seed=seed)
        start = time.perf_counter()
        for step in range(20001):
            if step in (0, 100, 1000, 5000, 20000):
                q = metrics.quality(solver.policy_for(game), zero_sum=True)
                rows.append({"seed": seed, "iterations": step, "exploitability": q["exploitability"],
                             "gains": q["deviation_gains"], "seconds": time.perf_counter()-start})
            if step < 20000:
                solver.step()
        solver.clear_caches()
    return {"schema": "rainman.sampled_hu_control/1", "game_sha256": game.sha256,
            "nodes": len(game.owner), "reference_cfrplus_100": reference,
            "units": "chips per hand", "rows": rows}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--output", type=Path)
    a = p.parse_args()
    data = json.dumps(run(), indent=2, allow_nan=False) + "\n"
    if a.output:
        a.output.write_text(data, encoding="utf-8")
    else:
        print(data, end="")


if __name__ == "__main__":
    main()
