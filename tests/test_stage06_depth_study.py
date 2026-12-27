import json

import pytest

from stage06.depth_study import depth_config, paired_analysis, study_config
from stage06.error_separation import make_game


def test_depth_configuration_and_game():
    study = study_config()
    assert study["depths_bb"] == [10, 25, 50, 100]
    a, b = depth_config(study, 10), depth_config(study, 100)
    assert a["training_boards"] == b["training_boards"]
    assert a["target_boards"] == b["target_boards"]
    assert a["stacks"] == [100, 100]
    assert b["stacks"] == [1000, 1000]
    with pytest.raises(ValueError):
        depth_config(study, 20)
    boards = a["training_boards"][0]
    shallow = make_game(2, boards)
    deep = make_game(2, boards, (1000, 1000))
    assert shallow.sha256 != deep.sha256


def test_paired_depth_analysis(tmp_path):
    study = {"depths_bb": [10, 25], "big_blind": 10,
             "base": {"seed": 3, "widths": [4], "sizes": [3], "replicates": 2,
                      "tasks": 2, "checkpoints": [2]}}
    dirs = {}
    def quality(x):
        return {"exploitability": x, "gains": [x, x]}
    for depth in study["depths_bb"]:
        d = tmp_path / str(depth)
        dirs[depth] = d
        (d / "models").mkdir(parents=True)
        (d / "targets").mkdir()
        (d / "config.json").write_text(json.dumps(depth_config(study, depth)))
        for r in range(2):
            m = {"width": 4, "replicate": r, "boards": 3, "reference": quality(.1),
                 "checkpoints": [{"iterations": 2, "source": quality(depth + r)}]}
            (d / "models" / f"{r}.json").write_text(json.dumps(m))
        for t in range(2):
            scores = [{"replicate": r, "boards": 3, "iterations": 2,
                       "source_reference_transfer": depth + r + t,
                       "sampled_transfer": depth + r + t + .2,
                       "missing_preflop_infosets": 0, "preflop_infosets": 1}
                      for r in range(2)]
            target = {"width": 4, "task": t, "reference": quality(.1), "scores": scores}
            (d / "targets" / f"{t}.json").write_text(json.dumps(target))
    result = paired_analysis(study, dirs, draws=20)
    delta = result["paired_vs_shallow"]["25-10"]["2"]["sampled_transfer"]
    assert delta["chips"]["mean"] == pytest.approx(15)
    assert delta["bb"]["ci95"] == pytest.approx([1.5, 1.5])
    with pytest.raises(ValueError):
        paired_analysis(study, {10: dirs[10]}, draws=20)


def test_sampled_and_compiled_deep_information_sets_agree():
    from stage06.error_separation import ranges
    from stage06.sampled_hu import SampledHU
    boards = study_config()["base"]["training_boards"][0]
    game = make_game(2, boards, (1000, 1000))
    solver = SampledHU(ranges(2), boards, stacks=(1000, 1000), seed=30)
    try:
        for _ in range(100):
            solver.step()
        assert set(solver.entries) <= set(game.keys)
        solver.policy_for(game)
        solver.current_policy_for(game)
    finally:
        solver.clear_caches()


def test_saved_depth_study_is_complete():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1] / "stage06" / "data" / "depth_study_v1"
    study = study_config()
    dirs = {d: root / f"bb{d}" for d in study["depths_bb"]}
    actual = paired_analysis(study, dirs, draws=20)
    saved = json.loads((root / "analysis.json").read_text())
    for depth, steps in actual["by_depth_iterations"].items():
        for step, metrics in steps.items():
            for name, units in metrics.items():
                for unit, values in units.items():
                    assert values["mean"] == pytest.approx(
                        saved["by_depth_iterations"][depth][step][name][unit]["mean"])


def test_first_observed_quality_thresholds():
    from stage06.depth_timing import first_hits
    rows = [{"iterations": 1, "elapsed_s": 2, "exploitability": 4},
            {"iterations": 10, "elapsed_s": 4, "exploitability": .5}]
    hits = first_hits(rows, (5, 1, .1))
    assert hits["5"]["iterations"] == 1
    assert hits["1"]["iterations"] == 10
    assert hits["0.1"] is None


def test_saved_depth_controls():
    from pathlib import Path
    from stage06.depth_timing import aggregate, first_hits
    root = Path(__file__).resolve().parents[1] / "stage06" / "data"
    control = json.loads((root / "depth_policy_control_v1" / "summary.json").read_text())
    assert [r["depth_bb"] for r in control["rows"]] == [10, 25, 50, 100]
    for row in control["rows"]:
        for q in [row["cfr_plus"], *row["mccfr"]]:
            for name in ("average", "current"):
                item = q[name]
                assert item["exploitability"] == pytest.approx(sum(item["gains"]) / 2)
    timing = json.loads((root / "depth_timing_v1" / "results.json").read_text())
    assert len(timing["records"]) == 12
    for row in timing["records"]:
        assert row["first_hits"] == first_hits(row["checkpoints"])
    assert timing["summary"] == aggregate(timing["records"])
