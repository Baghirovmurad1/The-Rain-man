import json
from pathlib import Path

import numpy as np
import pytest

from stage06.action_grid import PreflopGrid
from stage06.grid_study import COARSE, RICH, config, make_game, project, analyze
from stage06.sampled_hu import SampledHU
from stage06.error_separation import ranges
from stage06.strategic_study import extract_preflop


def test_raise_schedule_and_validation():
    assert RICH.max_raises == 4
    assert RICH.sizes(0, 10) == (25,)
    assert RICH.sizes(1, 25) == (75,)
    assert RICH.sizes(2, 75) == (165,)
    assert RICH.sizes(3, 165) == ()
    assert COARSE.max_raises == 1
    with pytest.raises(ValueError):
        PreflopGrid(open_to=(25, 20))
    with pytest.raises(ValueError):
        PreflopGrid(multipliers=("1",))
    with pytest.raises(ValueError):
        SampledHU(ranges(2), [(0, 1, 2, 3, 4)], max_raises=1, preflop_grid=RICH)


def test_compiled_sampled_and_projection_agree():
    boards = config()["training_boards"][0][:6]
    rich = make_game(2, boards, RICH)
    coarse = make_game(2, boards, COARSE)
    solver = SampledHU(ranges(2), boards, stacks=(1000,1000), open_to=RICH.open_to,
                       max_raises=RICH.max_raises, preflop_grid=RICH, seed=7)
    try:
        for _ in range(300):
            solver.step()
        assert set(solver.entries) <= set(rich.keys)
        solver.policy_for(rich)
        actions = [a for i, acts in enumerate(rich.actions)
                   if "board:" not in rich.keys[i][1] for a in acts]
        assert "raise:75" in actions and "raise:165" in actions
        ref = rich.uniform()
        projected, missing = project(rich, ref, extract_preflop(coarse, coarse.uniform()))
        assert missing > 0
        for i, key in enumerate(rich.keys):
            a, b = rich.info_offsets[i:i+2]
            if "board:" in key[1]:
                np.testing.assert_array_equal(projected[a:b], ref[a:b])
        bad = extract_preflop(coarse, coarse.uniform())
        bad[0][2] = ["invalid"] * len(bad[0][2])
        with pytest.raises(ValueError):
            project(rich, ref, bad)
    finally:
        solver.clear_caches()


def test_grid_analysis_decomposition():
    c = {"widths":[4], "sizes":[6], "replicates":1, "tasks":1,
         "checkpoints":[2], "seed":1}
    q = lambda x: {"exploitability":x}
    m = [{"width":4,"replicate":0,"boards":6,"rich_reference":q(.2),
          "coarse_reference":q(.1),"checkpoints":[{"iterations":2,"source":q(1)}]}]
    t = [{"width":4,"task":0,"reference":q(.3),"scores":[
        {"replicate":0,"boards":6,"iterations":2,"coarse_transfer":5,
         "rich_transfer":3,"sampled_transfer":4}]}]
    a = analyze(c,m,t,draws=10)["by_width_boards_iterations"]["4/6/2"]
    assert a["action_gap"]["mean"] == pytest.approx(2)
    assert a["board_gap"]["mean"] == pytest.approx(2.7)
    assert a["training_delta"]["mean"] == pytest.approx(1)
    with pytest.raises(ValueError):
        analyze(c,m,[],draws=10)


def test_saved_grid_studies():
    from stage06.grid_sampled import analyze as sampled_analysis, config as sampled_config
    root = Path(__file__).resolve().parents[1] / "stage06" / "data"
    for folder, conf, analysis, key in (
        ("action_grid_v1", config, analyze, "by_width_boards_iterations"),
        ("action_grid_sampled_v1", sampled_config, sampled_analysis, "by_boards_iterations"),
    ):
        d = root / folder
        c = json.loads((d / "config.json").read_text())
        assert c == conf()
        models = [json.loads(p.read_text()) for p in sorted((d / "models").glob("*.json"))]
        targets = [json.loads(p.read_text()) for p in sorted((d / "targets").glob("*.json"))]
        actual = analysis(c, models, targets, draws=20)[key]
        saved = json.loads((d / "analysis.json").read_text())[key]
        assert actual.keys() == saved.keys()
        for group in actual:
            if folder == "action_grid_v1":
                for metric in actual[group]:
                    assert actual[group][metric]["mean"] == pytest.approx(saved[group][metric]["mean"])
            else:
                assert actual[group]["mean"] == pytest.approx(saved[group]["mean"])
