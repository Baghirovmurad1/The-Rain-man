"""Versioned tree format and checked compilation. Values are in chips per hand."""
from dataclasses import dataclass
import hashlib
import json
import numpy as np

CHANCE = -1
TERMINAL = -2
SCHEMA = "rainman.efg/1"


def canonical(spec):
    return json.dumps(spec, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(spec):
    return hashlib.sha256(canonical(spec)).hexdigest()


@dataclass
class FlatGame:
    players: int
    owner: np.ndarray
    info: np.ndarray
    offsets: np.ndarray
    children: np.ndarray
    slots: np.ndarray
    chance: np.ndarray
    payoff: np.ndarray
    info_owner: np.ndarray
    info_offsets: np.ndarray
    keys: tuple
    actions: tuple
    edge_labels: tuple
    sha256: str

    @property
    def nslots(self):
        return int(self.info_offsets[-1])

    def uniform(self):
        out = np.empty(self.nslots, dtype=np.float64)
        for a, b in zip(self.info_offsets[:-1], self.info_offsets[1:]):
            out[a:b] = 1 / (b - a)
        return out


def compile_game(spec, *, constant_sum=None):
    """Compile a rooted tree in parent-before-child order; check perfect recall."""
    if spec.get("schema") != SCHEMA:
        raise ValueError("unsupported schema")
    players = spec["players"]
    if not isinstance(players, int) or players < 2:
        raise ValueError("players must be at least two")
    nodes = spec["nodes"]
    n = len(nodes)
    if not n:
        raise ValueError("empty tree")
    owner, info, offsets, children, slots, chance, payoff = [], [], [0], [], [], [], []
    edge_labels = []
    keys, actions, info_owner, info_offsets, lookup = [], [], [], [0], {}
    parents = [0] * n
    memories = [None] * n
    memories[0] = tuple(() for _ in range(players))
    info_memory = {}
    for i, node in enumerate(nodes):
        if memories[i] is None:
            raise ValueError(f"unreachable node {i}")
        p = node["owner"]
        if p not in (CHANCE, TERMINAL) and not 0 <= p < players:
            raise ValueError(f"invalid owner at {i}")
        edges = node.get("edges", [])
        pay = node.get("payoff", [0.0] * players)
        if len(pay) != players or not np.isfinite(pay).all():
            raise ValueError(f"invalid payoff at {i}")
        if p == TERMINAL:
            if edges:
                raise ValueError("terminal has edges")
            if constant_sum is not None and abs(sum(pay) - constant_sum) > 1e-9:
                raise ValueError("terminal sum mismatch")
        elif not edges:
            raise ValueError("nonterminal without edges")
        acts = tuple(e["action"] for e in edges)
        if len(set(acts)) != len(acts):
            raise ValueError("duplicate action")
        ii = -1
        if p >= 0:
            key = (p, node["info"])
            if not isinstance(key[1], str):
                raise ValueError("information key must be a string")
            if key not in lookup:
                lookup[key] = len(keys)
                keys.append(key)
                actions.append(acts)
                info_owner.append(p)
                info_offsets.append(info_offsets[-1] + len(acts))
                info_memory[key] = memories[i][p]
            ii = lookup[key]
            if actions[ii] != acts or info_memory[key] != memories[i][p]:
                raise ValueError("inconsistent actions or imperfect recall")
        if p == CHANCE:
            probs = [e["prob"] for e in edges]
            if not np.isfinite(probs).all() or min(probs) < 0 or abs(sum(probs) - 1) > 1e-12:
                raise ValueError("invalid chance distribution")
        owner.append(p)
        info.append(ii)
        payoff.append(pay)
        for j, e in enumerate(edges):
            c = e["child"]
            if not isinstance(c, int) or c <= i or c >= n or parents[c]:
                raise ValueError("invalid child or multiple parents")
            parents[c] += 1
            mem = list(memories[i])
            if p >= 0:
                mem[p] = mem[p] + ((ii, j),)
            memories[c] = tuple(mem)
            children.append(c)
            edge_labels.append(e["action"])
            slots.append(info_offsets[ii] + j if p >= 0 else -1)
            chance.append(float(e["prob"]) if p == CHANCE else 0.0)
        offsets.append(len(children))
    if parents[0] or any(x != 1 for x in parents[1:]):
        raise ValueError("not a tree")
    ints = lambda x: np.ascontiguousarray(x, dtype=np.int32)
    floats = lambda x: np.ascontiguousarray(x, dtype=np.float64)
    return FlatGame(players, ints(owner), ints(info), ints(offsets), ints(children),
                    ints(slots), floats(chance), floats(payoff), ints(info_owner),
                    ints(info_offsets), tuple(keys), tuple(actions), tuple(edge_labels), digest(spec))


def from_open_spiel(game):
    """Export a finite sequential OpenSpiel game, preserving information states."""
    nodes = []

    def visit(state):
        i = len(nodes)
        nodes.append({})
        if state.is_terminal():
            nodes[i] = {"owner": TERMINAL, "payoff": list(state.returns())}
        elif state.is_chance_node():
            edges = []
            nodes[i] = {"owner": CHANCE, "edges": edges}
            for a, prob in state.chance_outcomes():
                edges.append({"action": str(a), "prob": prob, "child": visit(state.child(a))})
        else:
            p = state.current_player()
            if p < 0:
                raise ValueError("only sequential games supported")
            edges = []
            nodes[i] = {"owner": p, "info": state.information_state_string(p), "edges": edges}
            for a in state.legal_actions():
                edges.append({"action": str(a), "child": visit(state.child(a))})
        return i

    visit(game.new_initial_state())
    return {"schema": SCHEMA, "players": game.num_players(), "nodes": nodes}


def from_leduc_tree(tree):
    """Adapter for the repository's Leduc-3p reference representation."""
    nodes = []

    def visit(i):
        j = len(nodes)
        nodes.append({})
        k = tree.kind[i]
        if k == 2:
            nodes[j] = {"owner": TERMINAL, "payoff": list(tree.payoff[i])}
        else:
            p = CHANCE if k == 0 else tree.player[i]
            edges = []
            nodes[j] = {"owner": p, "edges": edges}
            if p >= 0:
                nodes[j]["info"] = repr(tree.infoset_keys[tree.infoset[i]])
            for a, c in enumerate(tree.children[i]):
                e = {"action": str(a) if p == CHANCE else tree.actions[i][a], "child": visit(c)}
                if p == CHANCE:
                    e["prob"] = tree.probs[i][a]
                edges.append(e)
        return j

    visit(tree.root)
    return {"schema": SCHEMA, "players": 3, "nodes": nodes}
