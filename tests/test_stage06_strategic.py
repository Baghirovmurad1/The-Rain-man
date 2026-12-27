"""Joint HU continuation, public beliefs and independent settlement checks."""
from fractions import Fraction

import numpy as np
import pytest

from stage06 import betting
from stage06.beliefs import public_state
from stage06.cards import parse
from stage06.cpu import Solver
from stage06.game import CHANCE, TERMINAL, compile_game
from stage06.metrics import evaluate, quality
from stage06.preflop import Checkdown, build
from stage06.strategic import StrategicHU, board_label


def fixture_ranges():
    return [{parse("AsKs"): 1, parse("AhAd"): 1},
            {parse("QcQd"): 1, parse("JhTh"): 1}]


def make(boards=None, **kwargs):
    boards = boards or [parse("2c3d4h5s6c"), parse("Qh9h8c7d2s")]
    continuation = StrategicHU(boards, big_blind=10, **kwargs)
    spec = build((100, 100), fixture_ranges(), continuation, small_blind=5,
                 big_blind=10, open_to=(25,), max_raises=1)
    return compile_game(spec, constant_sum=0)


def test_checkdown_agrees_with_independent_existing_model():
    board = parse("2c3d4h5s6c")
    strategic = make([board], max_bets=0)
    baseline = compile_game(build((100, 100), fixture_ranges(),
                                  Checkdown(board=board, samples=None),
                                  small_blind=5, big_blind=10,
                                  open_to=(25,), max_raises=1), constant_sum=0)
    np.testing.assert_allclose(evaluate(strategic, strategic.uniform()),
                               evaluate(baseline, baseline.uniform()), atol=1e-12)


def test_public_beliefs_and_counterfactual_zero_reach():
    g = make()
    p = g.uniform()
    for i, (player, key) in enumerate(g.keys):
        if player == 0 and key.endswith("|()"):
            a, b = g.info_offsets[i:i+2]
            actions = g.actions[i]
            p[a:b] = 0
            chosen = "call" if key.startswith(str(tuple(sorted(parse("AsKs"))))) else "fold"
            p[a + actions.index(chosen)] = 1
    state = public_state(g, p, ("call",))
    assert state["reach"] == pytest.approx(.5)
    assert state["ranges"][0] == {tuple(sorted(parse("AsKs"))): 1}
    assert state["hand_values"][0][tuple(sorted(parse("AhAd")))]["counterfactual_mass"] > 0
    assert sum(state["joint"].values()) == pytest.approx(1)
    with pytest.raises(ValueError, match="absent"):
        public_state(g, p, ("invalid",))


def test_public_board_blockers_and_prefix_visibility():
    g = make()
    p = g.uniform()
    flop = tuple(sorted(parse("Qh9h8c")))
    h = ("call", "call", board_label(flop))
    state = public_state(g, p, h)
    assert tuple(sorted(parse("QcQd"))) in state["ranges"][1]  # Qh is a different card.
    assert sum(state["ranges"][1].values()) == pytest.approx(1)
    # Two runouts share a flop. The first flop decision has one infoset
    # per hand, regardless of which future turn/river will be dealt.
    shared = make([parse("Qh9h8c7d2s"), parse("Qh9h8c6d3s")])
    first = [key for (player, key) in shared.keys
             if player == 1 and key.endswith(repr(("call", "call", board_label(flop))))]
    assert len(first) == len(fixture_ranges()[1])
    # A board containing a private card removes that hand from the posterior.
    blocked = make([parse("Qc9h8c7d2s"), parse("2c3d4h5s6c")])
    f = tuple(sorted(parse("Qc9h8c")))
    posterior = public_state(blocked, blocked.uniform(), ("call", "call", board_label(f)))
    assert tuple(sorted(parse("QcQd"))) not in posterior["ranges"][1]


def test_joint_solver_and_strategic_actions():
    g = make()
    assert any("board:" in key and any(a.startswith("raise:") for a in actions)
               for (_, key), actions in zip(g.keys, g.actions))
    solver = Solver(g)
    before = quality(g, solver.average(), zero_sum=True)["exploitability"]
    for _ in range(100):
        solver.step()
    after = quality(g, solver.average(), zero_sum=True)["exploitability"]
    assert after < before
    assert np.isfinite(solver.current()).all()


def test_all_in_runout_and_settlement():
    board = parse("2c3d4h5s6c")
    cont = StrategicHU([board], big_blind=10)
    ranges = [{tuple(sorted(parse("AsKs"))): 1}, {parse("QcQd"): 1}]
    g = compile_game(build((20, 20), ranges, cont, small_blind=5,
                           big_blind=10, open_to=(20,), max_raises=1), constant_sum=0)
    # SB shoves, BB calls. The board plays a six-high straight for both.
    s = betting.start((20, 20), 5, 10)
    s = betting.play(s, ("raise", 20))
    s = betting.play(s, ("call", 10))
    assert s.closed
    assert betting.settle(s, (1, 1))[0] == (0, 0)
    h = ("raise:20", "call", board_label(tuple(sorted(board[:3]))),
         board_label(board[3:4]), board_label(board[4:5]))
    assert public_state(g, g.uniform(), h)["hand_values"][0][tuple(sorted(parse("AsKs")))]["conditional"] == 0


def test_configuration_and_rake():
    with pytest.raises(ValueError):
        StrategicHU([parse("2c3d4h5s6c")] * 2)
    with pytest.raises(ValueError):
        StrategicHU([parse("2c3d4h5s6c")], rake_rate=Fraction(1, 20), prizes=(1,))
    with pytest.raises(ValueError, match="blinds"):
        build((100, 100), fixture_ranges(), StrategicHU([parse("2c3d4h5s6c")], big_blind=10))
    g = compile_game(build((100, 100), fixture_ranges(),
                           StrategicHU([parse("2c3d4h5s6c")], big_blind=10,
                                       rake_rate=Fraction(1, 10)),
                           small_blind=5, big_blind=10, max_raises=0))
    assert sum(evaluate(g, g.uniform())) < 0
    with pytest.raises(ValueError):
        quality(g, g.uniform(), zero_sum=True)


def test_postflop_fold_and_showdown_payoffs():
    board = parse("2c3d4h5s6c")
    g = make([board])
    flop = board_label(tuple(sorted(board[:3])))
    turn, river = board_label(board[3:4]), board_label(board[4:5])
    # Limp/check creates a 20-chip pot. BB bets 10, SB folds.
    fold = public_state(g, g.uniform(), ("call", "call", flop, "raise:10", "fold"))
    assert all(v["conditional"] == pytest.approx(-10) for v in fold["hand_values"][0].values())
    assert all(v["conditional"] == pytest.approx(10) for v in fold["hand_values"][1].values())
    # Everyone checks through a board that plays for all fixture hands.
    h = ("call", "call", flop, "call", "call", turn, "call", "call",
         river, "call", "call")
    show = public_state(g, g.uniform(), h)
    assert all(v["conditional"] == 0 for row in show["hand_values"] for v in row.values())


def test_postflop_action_updates_range():
    board = parse("2c3d4h5s6c")
    g = make([board])
    policy = g.uniform()
    flop = board_label(tuple(sorted(board[:3])))
    suffix = repr(("call", "call", flop))
    value_hand = tuple(sorted(parse("QcQd")))
    for i, (player, key) in enumerate(g.keys):
        if player == 1 and key.endswith("|" + suffix):
            hand = tuple(map(int, key.split("|", 1)[0].strip("()").split(", ")))
            a, b = g.info_offsets[i:i+2]
            policy[a:b] = 0
            action = "raise:10" if hand == value_hand else "call"
            policy[a + g.actions[i].index(action)] = 1
    posterior = public_state(g, policy, ("call", "call", flop, "raise:10"))
    assert posterior["ranges"][1] == {value_hand: pytest.approx(1)}
