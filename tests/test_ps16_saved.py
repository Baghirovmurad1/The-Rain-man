"""PS16 at the level of saved strategies: verify loads policies from JSON and
recomputes exploitability (Tree + OpenSpiel) without re-solving anything.
Skipped without pyspiel; the CI openspiel job runs it."""
import json
import sys
from pathlib import Path

import pytest

pyspiel = pytest.importorskip("pyspiel")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "Desktop_organized_supplement/03_code"))
ps16 = pytest.importorskip("ps16_saved_strategies")

SAVED = ROOT / "Desktop_organized_supplement/04_results/ps16_saved_strategies.json"


def test_ps16_saved_strategies_verify():
    results = ps16.verify(str(SAVED))
    by_bet = {r["abstract_bet"]: r for r in results}
    # Own-abstraction exploitability is tiny; in the full two-size game it is ~0.10-0.12.
    assert by_bet[1.0]["own"] < 1e-6
    assert by_bet[2.0]["own"] < 1e-6
    assert by_bet[1.0]["full"] == pytest.approx(0.103, abs=2e-3)
    assert by_bet[2.0]["full"] == pytest.approx(0.123, abs=2e-3)


def test_ps16_saved_policies_are_normalized_and_cover_full_game():
    data = json.loads(SAVED.read_text(encoding="utf-8"))
    assert data["meta"]["full_game_lp_value"] == pytest.approx(0.0411764705882353, abs=1e-12)
    for row in data["abstractions"]:
        for saved in (row["abstract_policy"], row["translated_policy"]):
            for player in saved:
                for e in player:
                    assert sum(e["probs"]) == pytest.approx(1.0, abs=1e-9)
                    assert all(p >= 0 for p in e["probs"])
        # The off-tree bet branch gets exactly zero probability after translation.
        full_names = {e["suffix"]: e["actions"] for e in row["translated_policy"][0]}
        off = "b%g" % row["off_tree_bet"]
        for e in row["translated_policy"][0] + row["translated_policy"][1]:
            if off in e["actions"]:
                assert e["probs"][e["actions"].index(off)] == 0.0
