import numpy as np
import pytest

from stage06.cards import joint_ranges
from stage06.error_separation import configuration, make_game, ranges, summarize
from stage06.layered_metrics import LayeredMetrics
from stage06.sampled_hu import SampledHU
from stage06.scaling_study import apply_rows
from stage06.strategic_study import extract_preflop


def test_design_coverage_and_holdout():
    c = configuration(widths=(4, 8, 16), sizes=(3, 6), reps=2,
                      checkpoints=(2, 4), reference_iterations=2, tasks=2)
    assert c == configuration(widths=(4, 8, 16), sizes=(3, 6), reps=2,
                              checkpoints=(2, 4), reference_iterations=2, tasks=2)
    deals = list(joint_ranges(ranges(16)))
    train_flops = {tuple(b[:3]) for row in c["training_boards"] for b in row}
    for boards in c["training_boards"]:
        for a, b in deals:
            assert any(not set(a+b).intersection(board) for board in boards[:3])
    for boards in c["target_boards"]:
        assert all(tuple(b[:3]) not in train_flops for b in boards)
        for a, b in deals:
            assert any(not set(a+b).intersection(board) for board in boards)
    with pytest.raises(ValueError):
        configuration(widths=(8, 4))


def test_same_game_projection_and_exact_br():
    c = configuration(widths=(2,), sizes=(3,), reps=1, checkpoints=(2,),
                      reference_iterations=2, tasks=1)
    boards = c["training_boards"][0]
    game = make_game(2, boards)
    ref = game.uniform()
    projected, missing, total = apply_rows(game, ref, extract_preflop(game, ref))
    np.testing.assert_array_equal(projected, ref)
    assert missing == 0 and total > 0
    solver = SampledHU(ranges(2), boards, seed=11)
    try:
        for _ in range(20):
            solver.step()
        policy = solver.policy_for(game)
        q = LayeredMetrics(game).quality(policy, zero_sum=True)
        assert q["exploitability"] >= 0
        _, missing, _ = apply_rows(game, ref, solver.preflop_rows())
        assert missing <= total
    finally:
        solver.clear_caches()


def test_summary_separates_signed_transfer_delta():
    c = {"widths": [4], "sizes": [3], "replicates": 1,
         "tasks": 1, "checkpoints": [2]}
    models = [{"width": 4, "replicate": 0, "boards": 3,
               "reference": {"exploitability": .2},
               "checkpoints": [{"iterations": 2, "source": {"exploitability": .8}}]}]
    targets = [{"width": 4, "task": 0, "reference": {"exploitability": .1},
                "scores": [{"boards": 3, "replicate": 0, "iterations": 2,
                            "source_reference_transfer": 1.0, "sampled_transfer": .7,
                            "missing_preflop_infosets": 0}]}]
    s = summarize(c, models, targets)["by_width_boards_iterations"]["4/3/2"]
    assert s["board_transfer_gap"] == pytest.approx(.9)
    assert s["paired_training_delta"] == pytest.approx(-.3)
    with pytest.raises(ValueError):
        summarize(c, models, [])


def test_analysis_checks_quality_and_decomposes():
    from stage06.error_separation_analysis import analyze
    c = {"widths": [4], "sizes": [3], "replicates": 1, "tasks": 1,
         "checkpoints": [2], "seed": 1}
    def q(x):
        return {"exploitability": x, "gains": [x, x]}
    models = [{"width": 4, "replicate": 0, "boards": 3, "reference": q(.2),
               "checkpoints": [{"iterations": 2, "source": q(.8)}]}]
    targets = [{"width": 4, "task": 0, "reference": q(.1),
                "scores": [{"boards": 3, "replicate": 0, "iterations": 2,
                            "source_reference_transfer": 1.0, "sampled_transfer": .7,
                            "missing_preflop_infosets": 0, "preflop_infosets": 2}]}]
    a = analyze(c, models, targets, draws=10)["by_width_boards_iterations"]["4/3/2"]
    assert a["source_training_gap"]["mean"] == pytest.approx(.6)
    assert a["board_transfer_gap"]["mean"] + a["paired_training_delta"]["mean"] == pytest.approx(.6)
    models[0]["reference"]["gains"] = [0, 0]
    with pytest.raises(ValueError):
        analyze(c, models, targets, draws=10)


def test_saved_study_records():
    import json
    from pathlib import Path
    from stage06.error_separation_analysis import analyze
    root = Path(__file__).resolve().parents[1] / "stage06" / "data"
    for name in ("error_separation_v1", "error_separation_wide_v1"):
        d = root / name
        c = json.loads((d / "config.json").read_text())
        models = [json.loads(p.read_text()) for p in sorted((d / "models").glob("*.json"))]
        targets = [json.loads(p.read_text()) for p in sorted((d / "targets").glob("*.json"))]
        checked = analyze(c, models, targets, draws=20)["by_width_boards_iterations"]
        saved = json.loads((d / "analysis.json").read_text())["by_width_boards_iterations"]
        assert checked.keys() == saved.keys()
        for key in checked:
            for metric in checked[key]:
                assert checked[key][metric]["mean"] == pytest.approx(saved[key][metric]["mean"])
