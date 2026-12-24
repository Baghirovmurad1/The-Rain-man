"""Шаг 7/1: целостность базы знаний poker-knowledge и stage2-валидация."""
import json
import subprocess
import sys

from conftest import KB, ROOT


def _load_jsonl(path):
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def test_knowledge_cards_parse_and_ids_unique():
    cards = _load_jsonl(KB / "knowledge.jsonl")
    assert len(cards) >= 95
    assert len({c["id"] for c in cards}) == len(cards)
    assert {"E01", "E02", "E03", "E04", "E05", "E06", "E07", "E08", "E09"} <= {c["id"] for c in cards}
    for c in cards:
        assert {"id", "claim", "status"} <= set(c), c.get("id")


def test_state_controls_all_passed():
    state = json.loads((KB / "state.json").read_text(encoding="utf-8"))
    assert len(state["controls"]) == 6
    assert all(v["passed"] for v in state["controls"].values())
    assert state["open_questions"] == []
    assert state["failed_checks"] == []


def test_fragments_and_progress_parse():
    frags = _load_jsonl(KB / "fragments.jsonl")
    prog = _load_jsonl(KB / "progress.jsonl")
    assert len(frags) == 1104
    assert len(prog) >= 29


def test_stage2_validation_script_passes():
    r = subprocess.run([sys.executable, str(ROOT / "stage2" / "validate_stage2.py")],
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr
    assert "OK Stage 02" in r.stdout
