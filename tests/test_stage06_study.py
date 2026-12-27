"""Study sampling, transfer, aggregation and restart regressions."""
import json
import numpy as np
import pytest

from stage06.strategic_study import config_for, run, summarize, seed_for


def test_sampling_and_splits():
    a = config_for(4, 2, (2, 4), 2, 20261229, 2)
    b = config_for(4, 2, (2, 4), 2, 20261229, 2)
    assert a == b
    train = {tuple(b[:3]) for row in a["training_boards"] for b in row}
    test = {tuple(b[:3]) for row in a["target_boards"] for b in row}
    assert not train & test
    assert seed_for(1, "train", 0) != seed_for(1, "task", 0)
    with pytest.raises(ValueError):
        config_for(1, 1, (), 1, 0, 1)


def test_paired_crossed_bootstrap():
    config = {"tasks": 2, "replicates": 2, "sizes": [3, 12], "seed": 3}
    records = [{"task": t, "reference_exploitability": .1,
                "scores": [{"replicate": r, "size": n, "exploitability": r+t+n}
                           for r in range(2) for n in (3, 12)]} for t in range(2)]
    summary = summarize(config, records, 100)
    np.testing.assert_allclose(summary["by_training_boards"]["12"]["paired_change_ci95"], [9, 9])
    records[0]["scores"].pop()
    with pytest.raises(ValueError):
        summarize(config, records, 10)


def test_small_study_and_resume(tmp_path):
    args = dict(tasks=2, replicates=1, sizes=(1, 2), iterations=2,
                seed=9, task_boards=1, bootstrap=10)
    a = run(tmp_path, **args)
    log = (tmp_path / "tasks.jsonl").read_text()
    b = run(tmp_path, **args)
    assert a == b
    assert log == (tmp_path / "tasks.jsonl").read_text()
    assert len([json.loads(line) for line in log.splitlines()]) == 2
    with pytest.raises(ValueError):
        run(tmp_path, **{**args, "seed": 10})
