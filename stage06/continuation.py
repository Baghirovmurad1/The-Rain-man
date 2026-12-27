"""Controlled HU river continuation with explicit per-hand values."""
import numpy as np
from .cards import normalize_range, joint_ranges, rank_board
from .game import SCHEMA, CHANCE, TERMINAL


def river_game(board, ranges, pot=2, bet=1):
    """One bet size, no raises, equal prior contributions and zero rake."""
    if len(board) != 5 or len(ranges) != 2 or pot <= 0 or bet <= 0:
        raise ValueError("invalid restricted river")
    ranges = [normalize_range(r, board) for r in ranges]
    deals = joint_ranges(ranges, board)
    nodes = [{"owner": CHANCE, "edges": []}]
    def add(node):
        nodes.append(node)
        return len(nodes)-1
    def terminal(v):
        return add({"owner": TERMINAL, "payoff": [v, -v]})
    def decision(player, hand, history, branches):
        edges = [{"action": a, "child": c} for a, c in branches]
        return add({"owner": player, "info": repr(hand) + "|" + history, "edges": edges})
    root_entries = []
    for hands, probability in sorted(deals.items()):
        a, b = (rank_board(h, board) for h in hands)
        sign = (a > b) - (a < b)
        def leaf(v):
            return {"owner": TERMINAL, "payoff": [v, -v]}
        def act(p, hist, branches):
            return {"owner": p, "info": repr(hands[p]) + "|" + hist, "branches": branches}
        subtree = act(0, "", [
            ("check", act(1, "x", [
                ("check", leaf(sign*pot/2)),
                ("bet", act(0, "xb", [("fold", leaf(-pot/2)),
                                      ("call", leaf(sign*(pot/2+bet)))]))])),
            ("bet", act(1, "b", [("fold", leaf(pot/2)), ("call", leaf(sign*(pot/2+bet)))]))])
        def emit(tree):
            if tree["owner"] == TERMINAL:
                return add(tree)
            edges = []
            idx = add({"owner": tree["owner"], "info": tree["info"], "edges": edges})
            for action, sub in tree["branches"]:
                edges.append({"action": action, "child": emit(sub)})
            return idx
        root_entries.append({"action": repr(hands), "prob": probability, "child": emit(subtree)})
    nodes[0]["edges"] = root_entries
    return {"schema": SCHEMA, "players": 2, "nodes": nodes,
            "metadata": {"type": "restricted_river", "board": list(board), "pot": pot,
                         "bet": bet, "ranges": [[(list(h), w) for h, w in sorted(r.items())] for r in ranges],
                         "units": "chips", "rake": 0}}


def hand_values(game, policy, board, ranges):
    """Counterfactual values exclude own range weight and condition on own hand.

    Raw values sum opponent range weights over compatible hands. Conditional
    values divide by that compatible mass. Board blockers are removed first.
    """
    from .metrics import probabilities, check_policy
    from .game import TERMINAL
    import ast
    check_policy(game, policy)
    ranges = [normalize_range(r, board) for r in ranges]
    values = np.zeros_like(game.payoff)
    for i in range(len(game.owner)-1, -1, -1):
        if game.owner[i] == TERMINAL:
            values[i] = game.payoff[i]
        else:
            a, b = game.offsets[i:i+2]
            values[i] = probabilities(game, policy, i) @ values[game.children[a:b]]
    out = [{h: [0.0, 0.0] for h in r} for r in ranges]
    a, b = game.offsets[:2]
    # Root chance action strings encode the private deal in river_game order.
    for edge in range(a, b):
        hands = ast.literal_eval(game_spec_action(game, edge))
        for p in range(2):
            weight = ranges[1-p][hands[1-p]]
            cell = out[p][hands[p]]
            cell[0] += weight * values[game.children[edge], p]
            cell[1] += weight
    return [{h: {"counterfactual": v, "compatible_mass": mass,
                 "conditional": v/mass if mass else None}
             for h, (v, mass) in row.items()} for row in out]


def game_spec_action(game, edge):
    # Chance labels are retained by the compiler separately from numeric arrays.
    return game.edge_labels[edge]
