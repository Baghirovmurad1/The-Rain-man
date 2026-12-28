import json
from pathlib import Path

import pytest

from stage06.nlhe_cards import (
    evaluate_7,
    generate_combos,
    hand_class,
    parse_card,
    preflop_classes,
)


def test_rank7_recognizes_royal_flush():
    cards = [parse_card(card) for card in ("As", "Ks", "Qs", "Js", "Ts", "2d", "3c")]
    assert evaluate_7(cards)[:1] == (8,)


def test_rank7_recognizes_quads():
    cards = [parse_card(card) for card in ("As", "Ad", "Ah", "Ac", "Kd", "Qs", "Jc")]
    assert evaluate_7(cards)[:1] == (7,)


def test_rank7_breaks_full_house_ties():
    a = [parse_card(card) for card in ("As", "Ad", "Ah", "Kd", "Kh", "2s", "3c")]
    b = [parse_card(card) for card in ("Qs", "Qd", "Qh", "Ks", "Kh", "2s", "3c")]
    assert evaluate_7(a) > evaluate_7(b)


def test_preflop_classes_and_combos_are_complete():
    assert len(preflop_classes()) == 169
    assert len(set(preflop_classes())) == 169
    assert len(generate_combos()) == 1326


def test_combo_generation_applies_blockers():
    blocked = ("As", "Kd", "Qh")
    combos = generate_combos(blocked)
    assert len(combos) == 1176
    for combo in combos:
        assert not set(combo).intersection({parse_card(card) for card in blocked})


@pytest.mark.parametrize(
    ("cards", "name"),
    [
        (("As", "Ah"), "AA"),
        (("As", "Ks"), "AKs"),
        (("As", "Kd"), "AKo"),
        (("2s", "Jh"), "J2o"),
    ],
)
def test_canonical_hand_classes(cards, name):
    combo = tuple(parse_card(card) for card in cards)
    assert hand_class(combo) == name


def test_game_spec_is_readable_and_has_expected_tasks():
    spec_path = Path(__file__).resolve().parents[1] / "stage06" / "game_spec.json"
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    assert spec["schema_version"] == 1
    assert {task["id"] for task in spec["tasks"]} == {
        "HU-100BB-CHECKDOWN",
        "HU-PUSH-FOLD-20BB",
        "6MAX-100BB-CHIPEV",
    }
