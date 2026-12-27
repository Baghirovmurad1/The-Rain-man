import json
from pathlib import Path

import pytest

from stage06.action_grid import PreflopGrid
from stage06.multi_size_study import SINGLE, MULTI, config, game, analyze
from stage06.grid_study import project
from stage06.strategic_study import extract_preflop
from stage06.sampled_hu import SampledHU
from stage06.error_separation import ranges


def test_nested_grid():
    assert MULTI.sizes(1, 25) == (62, 75)
    assert MULTI.sizes(2, 75) == (150, 165, 187)
    assert MULTI.max_raises == SINGLE.max_raises
    for r in (0, 1, 2, 3):
        assert set(SINGLE.sizes(r, 75)) <= set(MULTI.sizes(r, 75))
    with pytest.raises(ValueError):
        PreflopGrid(alternatives=(("2",),))


def test_projection_and_sampled_keys():
    boards = config()["training_boards"][0][:6]
    single, multi = game(2, boards, SINGLE), game(2, boards, MULTI)
    _, missing = project(multi, multi.uniform(), extract_preflop(single, single.uniform()))
    assert missing > 0
    solver = SampledHU(ranges(2), boards, stacks=(1000,1000), max_raises=MULTI.max_raises,
                       preflop_grid=MULTI, seed=11)
    try:
        for _ in range(200):
            solver.step()
        assert set(solver.entries) <= set(multi.keys)
        solver.policy_for(multi)
    finally:
        solver.clear_caches()


def test_saved_results():
    d = Path(__file__).resolve().parents[1] / "stage06/data/multi_size_v1"
    c = json.loads((d/"config.json").read_text())
    assert c == config()
    models = [json.loads(p.read_text()) for p in sorted((d/"models").glob("*.json"))]
    targets = [json.loads(p.read_text()) for p in sorted((d/"targets").glob("*.json"))]
    actual = analyze(c,models,targets)["groups"]
    saved = json.loads((d/"analysis.json").read_text())["groups"]
    for key in actual:
        for metric in actual[key]:
            assert actual[key][metric]["mean"] == pytest.approx(saved[key][metric]["mean"])
