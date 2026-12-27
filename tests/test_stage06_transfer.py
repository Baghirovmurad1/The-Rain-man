"""Regression tests for strategic policy transfer."""
import numpy as np
import pytest

from stage06.cards import parse
from stage06.metrics import check_policy, quality
from stage06.strategic import board_label
from stage06.strategic_validation import make_game, RUNOUTS
from stage06.transfer import lift_preflop, lift_strategic


def test_identity_transfer():
    g = make_game(RUNOUTS["train"], False)
    rng = np.random.default_rng(42)
    p = rng.random(g.nslots)
    p /= np.repeat(np.add.reduceat(p, g.info_offsets[:-1]), np.diff(g.info_offsets))
    lifted, stats = lift_strategic(g, g, p)
    np.testing.assert_allclose(lifted, p, rtol=0, atol=1e-15)
    assert stats["fallback_infosets"] == 0
    assert stats["mapped_raises_across_infoset_histories"] == 0


def test_expanded_raise_maps_to_nearest_source_history():
    small = make_game(RUNOUTS["train"], False)
    large = make_game(RUNOUTS["train"], True)
    flop = board_label(tuple(sorted(parse("Qh9h8c"))))
    hand = str(tuple(sorted(parse("AsKs"))))
    source_key = (0, hand + "|" + repr(("call", "call", flop, "raise:10")))
    target_key = (0, hand + "|" + repr(("call", "call", flop, "raise:20")))
    p = small.uniform()
    i = small.keys.index(source_key)
    a, b = small.info_offsets[i:i+2]
    p[a:b] = 0
    p[a + small.actions[i].index("fold")] = 1
    lifted, stats = lift_strategic(small, large, p)
    j = large.keys.index(target_key)
    x, y = large.info_offsets[j:j+2]
    assert lifted[x + large.actions[j].index("fold")] == 1
    check_policy(large, lifted)
    assert stats["mapped_raises_across_infoset_histories"] > 0
    assert quality(large, lifted, zero_sum=True)["exploitability"] >= 0


def test_preflop_transfer_preserves_target_postflop():
    source = make_game(RUNOUTS["train"], True)
    target = make_game(RUNOUTS["test"], True)
    sp, tp = source.uniform(), target.uniform()
    # Make source preflop deterministic, leaving target postflop uniform.
    for i, (_, key) in enumerate(source.keys):
        if "board:" not in key:
            a, b = source.info_offsets[i:i+2]
            sp[a:b] = 0
            sp[a] = 1
    lifted = lift_preflop(source, target, sp, tp)
    for i, (_, key) in enumerate(target.keys):
        a, b = target.info_offsets[i:i+2]
        if "board:" in key:
            np.testing.assert_array_equal(lifted[a:b], tp[a:b])
        else:
            assert lifted[a] == 1
    with pytest.raises(ValueError):
        lift_preflop(source, target, sp * 0, tp)


def test_missing_public_runout_uses_documented_fallback():
    small = make_game(RUNOUTS["train"], False)
    target = make_game(RUNOUTS["test"], True)
    lifted, stats = lift_strategic(small, target, small.uniform())
    assert stats["fallback_infosets"] > 0
    check_policy(target, lifted)


def test_public_flop_splits_are_disjoint():
    from stage06.strategic_validation import POOLED_TRAIN
    train = {tuple(sorted(parse(b)[:3])) for b in POOLED_TRAIN}
    valid = {tuple(sorted(parse(b)[:3])) for b in RUNOUTS["validation"]}
    test = {tuple(sorted(parse(b)[:3])) for b in RUNOUTS["test"]}
    assert not (train & valid or train & test or valid & test)
