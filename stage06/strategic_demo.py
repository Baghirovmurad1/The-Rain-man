"""Reproduce the restricted HU continuation comparison."""
import argparse
import json
from pathlib import Path
import time

import numpy as np

from .beliefs import public_state
from .cards import parse
from .cpu import Solver
from .game import compile_game
from .metrics import quality
from .preflop import build
from .strategic import StrategicHU, board_label


def run(iterations=100):
    if iterations < 1:
        raise ValueError("positive iteration count required")
    boards = [parse("2c3d4h5s6c"), parse("Qh9h8c7d2s"), parse("Qh9h8c6d3s")]
    ranges = [{parse("AsKs"): 1, parse("AhAd"): 1},
              {parse("QcQd"): 1, parse("JhTh"): 1}]
    start = time.perf_counter()
    def make(cap):
        c = StrategicHU(boards, big_blind=10, max_bets=cap)
        spec = build((100, 100), ranges, c, small_blind=5, big_blind=10,
                     open_to=(25,), max_raises=1)
        return compile_game(spec, constant_sum=0), spec["metadata"]
    game, metadata = make(1)
    checkdown, _ = make(0)
    build_s = time.perf_counter() - start
    joint, base = Solver(game), Solver(checkdown)
    rows = []
    start = time.perf_counter()
    checkpoints = sorted({min(iterations, 10), min(iterations, 50), iterations})
    for t in range(1, iterations + 1):
        joint.step()
        base.step()
        if t not in checkpoints:
            continue
        jp, bp = joint.average(), base.average()
        # Transfer only preflop decisions. Both evaluated profiles share the
        # same postflop policy, so the difference isolates preflop transfer.
        lifted = jp.copy()
        lookup = {k: i for i, k in enumerate(checkdown.keys)}
        tv = []
        for i, key in enumerate(game.keys):
            if "board:" in key[1]:
                continue
            j = lookup[key]
            if game.actions[i] != checkdown.actions[j]:
                raise ValueError("incompatible preflop actions")
            a, b = game.info_offsets[i:i+2]
            x, y = checkdown.info_offsets[j:j+2]
            tv.append(float(np.abs(jp[a:b] - bp[x:y]).sum()/2))
            lifted[a:b] = bp[x:y]
        jq = quality(game, jp, zero_sum=True)
        bq = quality(game, lifted, zero_sum=True)
        rows.append({"iterations": t, "joint_quality": jq,
                     "checkdown_preflop_in_joint_game": bq,
                     "mean_preflop_policy_total_variation": float(np.mean(tv))})
    train_eval_s = time.perf_counter() - start
    flop = tuple(sorted(boards[1][:3]))
    posterior = public_state(game, joint.average(), ("call", "call", board_label(flop)))
    return {"schema": "rainman.strategic_hu_demo/1", "metadata": metadata,
            "range_weights": [[(list(h), w) for h, w in r.items()] for r in ranges],
            "game_sha256": game.sha256, "nodes": len(game.owner),
            "infosets": len(game.keys), "checkpoints": rows,
            "public_example": {"history": ["call", "call", board_label(flop)],
                               "reach": posterior["reach"],
                               "ranges": [[(list(h), w) for h, w in sorted(r.items())]
                                          for r in posterior["ranges"]]
                               if posterior["ranges"] is not None else None},
            "timing_seconds": {"build_both": build_s, "train_and_evaluate": train_eval_s},
            "comparison": "same joint game and joint postflop policy; exact best responses in restricted tree"}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--iterations", type=int, default=100)
    p.add_argument("--output", type=Path)
    args = p.parse_args()
    result = json.dumps(run(args.iterations), ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if args.output:
        args.output.write_text(result, encoding="utf-8")
    else:
        print(result, end="")


if __name__ == "__main__":
    main()
