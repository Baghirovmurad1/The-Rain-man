"""Scaling protocol and policy projection regressions."""
import json

import numpy as np
import pytest

from stage06.scaling_study import config_for, summarize, apply_rows
from stage06.strategic_validation import make_game, RUNOUTS
from stage06.strategic_study import extract_preflop


def test_scaling_splits_and_nested_pools():
    c = config_for((10, 20, 30), 2, (10, 20), 3, 3, 70, 10)
    d = config_for((10, 20, 30), 2, (10, 20), 3, 3, 70, 10)
    assert c == d
    assert all(len(row) == 30 for row in c["training_boards"])
    train = {tuple(b[:3]) for row in c["training_boards"] for b in row}
    assert all(tuple(b[:3]) not in train for row in c["target_boards"] for b in row)
    with pytest.raises(ValueError):
        config_for((20, 10), 1, (1,), 1, 3, 1, 1)


def test_projection_and_missing_information_sets():
    game = make_game(RUNOUTS["train"], False)
    ref = game.uniform()
    rows = extract_preflop(game, ref)
    projected, missing, total = apply_rows(game, ref, rows)
    np.testing.assert_array_equal(projected, ref)
    assert missing == 0 and total == len(rows)
    _, missing, _ = apply_rows(game, ref, rows[:-1])
    assert missing == 1


def test_summary_paired_shape():
    c = {"sizes": [100, 500], "checkpoints": [2, 4], "replicates": 2,
         "tasks": 2, "seed": 42}
    rows = [{"task": i, "reference_exploitability": .1,
             "scores": [{"replicate": r, "boards": n, "iterations": t,
                         "exploitability": n+t+r+i, "missing_preflop_infosets": 0}
                        for r in range(2) for n in c["sizes"] for t in c["checkpoints"]]}
            for i in range(2)]
    s = summarize(c, rows, 20)
    assert s["by_boards_iterations"]["100/2"]["mean"] == 103
    rows[0]["scores"].pop()
    with pytest.raises(ValueError):
        summarize(c, rows, 20)


def test_paired_analysis():
    from stage06.scaling_analysis import analyze
    c = {"sizes": [100, 500], "checkpoints": [2, 4], "replicates": 2,
         "tasks": 2, "seed": 42}
    rows = [{"task": i, "scores": [
        {"replicate": r, "boards": n, "iterations": t,
         "exploitability": i+r+n/100-t}
        for r in range(2) for n in c["sizes"] for t in c["checkpoints"]]}
        for i in range(2)]
    a = analyze(c, rows, 20)
    np.testing.assert_allclose(a["adjacent_board_sizes"]["500-100@4"]["ci95"], [4, 4])
    np.testing.assert_allclose(a["adjacent_iterations"]["4-2@100"]["ci95"], [-2, -2])
