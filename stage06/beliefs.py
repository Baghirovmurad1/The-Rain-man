"""Public-history beliefs and counterfactual hand values in a compiled HU game."""
import ast
from collections import defaultdict

import numpy as np

from .game import CHANCE, TERMINAL
from .metrics import check_policy, probabilities


def public_state(game, policy, history=()):
    """Evaluate a public path using the joint game and its behavioral policy.

    History is a tuple of action labels, including board_label events. The
    private root deal is integrated out. Counterfactual values include chance
    and opponent reach, with the queried player's own past reach omitted.
    """
    if game.players != 2 or game.owner[0] != CHANCE:
        raise ValueError("HU game with private deal at root required")
    check_policy(game, policy)
    values = np.zeros_like(game.payoff)
    for i in range(len(game.owner)-1, -1, -1):
        if game.owner[i] == TERMINAL:
            values[i] = game.payoff[i]
        else:
            a, b = game.offsets[i:i+2]
            values[i] = probabilities(game, policy, i) @ values[game.children[a:b]]

    mass = 0.0
    joint = defaultdict(float)
    cells = [defaultdict(lambda: [0.0, 0.0]) for _ in range(2)]
    matched = 0
    a, b = game.offsets[:2]
    for edge in range(a, b):
        hands = ast.literal_eval(game.edge_labels[edge])
        if len(hands) != 2:
            raise ValueError("extra private dead ranges are unsupported")
        node = int(game.children[edge])
        prob = float(game.chance[edge])
        cf = [prob, prob]
        for label in history:
            owner = game.owner[node]
            if owner == TERMINAL:
                break
            lo, hi = game.offsets[node:node+2]
            options = [j for j in range(lo, hi) if game.edge_labels[j] == label]
            if len(options) != 1:
                break
            j = options[0]
            w = float(game.chance[j] if owner == CHANCE else policy[game.slots[j]])
            prob *= w
            for p in range(2):
                if owner != p:
                    cf[p] *= w
            node = int(game.children[j])
        else:
            matched += 1
            mass += prob
            if prob:
                joint[hands] += prob
            for p in range(2):
                cell = cells[p][hands[p]]
                cell[0] += cf[p] * float(values[node, p])
                cell[1] += cf[p]
    if not matched:
        raise ValueError("public history is absent from the game")
    marginals = [defaultdict(float) for _ in range(2)]
    if mass:
        for hands, weight in joint.items():
            for p in range(2):
                marginals[p][hands[p]] += weight / mass
    hand_values = [
        {h: {"counterfactual": v, "counterfactual_mass": m,
             "conditional": v/m if m else None} for h, (v, m) in row.items()}
        for row in cells
    ]
    return {"reach": mass,
            "joint": {h: w/mass for h, w in joint.items()} if mass else None,
            "ranges": [dict(r) for r in marginals] if mass else None,
            "hand_values": hand_values}
