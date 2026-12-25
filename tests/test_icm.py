"""ICM implementation (extracted from poker_supplement_experiments.icm, which
itself imports pyspiel at module level) vs an independent brute-force check."""
import ast
import itertools
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "Desktop_organized_supplement/03_code/poker_supplement_experiments.py"


def _repo_icm():
    tree = ast.parse(SRC.read_text(encoding="utf-8"))
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "icm")
    ns = {"itertools": itertools, "np": np}
    exec(compile(ast.Module(body=[fn], type_ignores=[]), str(SRC), "exec"), ns)
    return ns["icm"]


def _bruteforce_icm(stacks, payouts):
    stacks = np.array(stacks, float)
    out = np.zeros(len(stacks))
    for perm in itertools.permutations(range(len(stacks))):
        prob, left = 1.0, stacks.sum()
        for i in perm:
            if left > 0:
                prob *= stacks[i] / left
                left -= stacks[i]
        for k, i in enumerate(perm):
            if k < len(payouts):
                out[i] += prob * payouts[k]
    return out


def test_icm_matches_bruteforce():
    icm = _repo_icm()
    for stacks, payouts in [([50, 30, 20], [70, 30]), ([100, 60, 25, 15], [50, 30, 20, 10])]:
        got = np.asarray(icm(stacks, payouts), float)
        want = _bruteforce_icm(stacks, payouts)
        assert np.allclose(got, want, atol=1e-12)
        assert got.sum() == pytest.approx(sum(payouts))
