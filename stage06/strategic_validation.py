"""Independent public-runout splits and expanded postflop grid evaluation."""
import argparse
import json
import platform
from pathlib import Path
import time

from .cards import parse
from .cpu import Solver
from .game import compile_game
from .metrics import quality
from .preflop import build
from .strategic import StrategicHU
from .transfer import lift_preflop, lift_strategic


# Fixed before the experiment. The split unit is a complete public flop.
RUNOUTS = {
    "train": ("2c3d4h5s6c", "Qh9h8c7d2s", "Qh9h8c6d3s"),
    "validation": ("2d7s9cJdTs", "3c5h8sKd2h", "4c4d7h9s6d"),
    "test": ("Ac6c8d3h5s", "9dTdKc2s7c", "5d6h7s8h9h"),
}
RANGES = (("AsKs", "AhAd"), ("QcQd", "JhTh"))
# Additional training-only runouts, sampled once with seed 78123 from the
# deck excluding the four fixture hands. The held-out flops are excluded.
POOLED_TRAIN = RUNOUTS["train"] + (
    "Kh7sJcKd9d", "7dJcKdKh2c", "4c7d6hKhTs", "6dKc5d2d7h",
    "7h9s8h8d6c", "4sKd9sTs7d", "9hTcJc6cAc", "2d3d7sTs9s", "8d3h7h4d8h",
)


def make_game(boards, expanded):
    ranges = [{parse(h): 1 for h in r} for r in RANGES]
    continuation = StrategicHU([parse(b) for b in boards], big_blind=10,
                               pot_fractions=("1/2", "1") if expanded else ("1/2",),
                               max_bets=1)
    spec = build((100, 100), ranges, continuation, small_blind=5, big_blind=10,
                 open_to=(25,), max_raises=1)
    return compile_game(spec, constant_sum=0)


def solve(game, iterations):
    solver = Solver(game)
    for _ in range(iterations):
        solver.step()
    return solver.average()


def run(iterations=100):
    if iterations < 1:
        raise ValueError("positive iteration count required")
    seen = set()
    for boards in RUNOUTS.values():
        flops = {tuple(sorted(parse(b)[:3])) for b in boards}
        if seen & flops:
            raise ValueError("public flop leakage between splits")
        seen |= flops
    heldout_flops = {tuple(sorted(parse(b)[:3]))
                     for name in ("validation", "test") for b in RUNOUTS[name]}
    pooled_flops = {tuple(sorted(parse(b)[:3])) for b in POOLED_TRAIN}
    if heldout_flops & pooled_flops:
        raise ValueError("pooled training includes held-out flops")
    t0 = time.perf_counter()
    pooled_game = make_game(POOLED_TRAIN, True)
    pooled_policy = solve(pooled_game, iterations)
    pooled_seconds = time.perf_counter() - t0
    results = {}
    train_game = train_policy = None
    for name, boards in RUNOUTS.items():
        t0 = time.perf_counter()
        small, large = make_game(boards, False), make_game(boards, True)
        built = time.perf_counter()
        sp, lp = solve(small, iterations), solve(large, iterations)
        trained = time.perf_counter()
        lifted, mapping = lift_strategic(small, large, sp)
        row = {"boards": boards, "small_nodes": len(small.owner), "large_nodes": len(large.owner),
               "small_game_sha256": small.sha256, "large_game_sha256": large.sha256,
               "small_quality": quality(small, sp, zero_sum=True),
               "expanded_quality": quality(large, lp, zero_sum=True),
               "lifted_small_quality": quality(large, lifted, zero_sum=True),
               "mapping": mapping}
        if name == "train":
            train_game, train_policy = large, lp
        else:
            hybrid = lift_preflop(train_game, large, train_policy, lp)
            row["train_preflop_in_heldout"] = quality(large, hybrid, zero_sum=True)
            pooled = lift_preflop(pooled_game, large, pooled_policy, lp)
            row["pooled_preflop_in_heldout"] = quality(large, pooled, zero_sum=True)
        row["seconds"] = {"build": built-t0, "train": trained-built,
                          "evaluate": time.perf_counter()-trained}
        results[name] = row
    return {"schema": "rainman.strategic_validation/1", "iterations": iterations,
            "python": platform.python_version(), "platform": platform.platform(),
            "ranges": RANGES, "stacks": [100, 100], "blinds": [5, 10],
            "preflop_open_to": [25], "max_preflop_raises": 1, "max_postflop_bets": 1,
            "small_pot_fractions": ["1/2"], "expanded_pot_fractions": ["1/2", "1"],
            "units": "chips per hand; exploitability = NashConv / 2",
            "scope": "finite runouts and exact best responses in each specified tree",
            "pooled_training_boards": POOLED_TRAIN,
            "pooled_training_nodes": len(pooled_game.owner),
            "pooled_training_seconds": pooled_seconds,
            "pooled_training_quality": quality(pooled_game, pooled_policy, zero_sum=True),
            "heldout_protocol": "train or pooled-train preflop transferred to held-out expanded game; "
                                "both profiles use the held-out solver's postflop policy",
            "results": results}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--iterations", type=int, default=100)
    p.add_argument("--output", type=Path)
    args = p.parse_args()
    data = json.dumps(run(args.iterations), indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    if args.output:
        args.output.write_text(data, encoding="utf-8")
    else:
        print(data, end="")


if __name__ == "__main__":
    main()
