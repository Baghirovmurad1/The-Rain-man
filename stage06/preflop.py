"""Bounded preflop trees with an explicit checkdown continuation."""
from fractions import Fraction
from functools import lru_cache
from itertools import combinations
import hashlib
import math
import random
from . import betting
from .cards import DECK, joint_ranges, rank7, validate
from .game import SCHEMA, CHANCE, TERMINAL


def icm(stacks, prizes):
    """Independent chip model. Simultaneous zero stacks split remaining prizes."""
    if any(x < 0 for x in stacks) or any(x < 0 for x in prizes) or len(prizes) > len(stacks):
        raise ValueError("invalid ICM input")
    prizes = tuple(prizes) + (0,) * (len(stacks) - len(prizes))
    result = [0.0] * len(stacks)
    def visit(active, place, probability):
        if not active:
            return
        total = sum(stacks[i] for i in active)
        if not total:
            share = sum(prizes[place:]) / len(active)
            for i in active:
                result[i] += probability * share
            return
        for i in active:
            if stacks[i]:
                p = probability * stacks[i] / total
                result[i] += p * prizes[place]
                visit(tuple(j for j in active if j != i), place + 1, p)
    visit(tuple(range(len(stacks))), 0, 1.0)
    if abs(sum(result) - sum(prizes)) > 1e-8:
        raise ArithmeticError("ICM prize conservation")
    return result


def utility(s, ranks, rake_rate, rake_cap, prizes):
    net, _ = betting.settle(s, ranks, rake_rate, rake_cap)
    if prizes is None:
        return tuple(float(x) for x in net)
    if rake_rate:
        raise ValueError("tournament ICM with rake is outside this specification")
    final = [x + y for x, y in zip(s.initial, net)]
    base = icm(s.initial, prizes)
    return tuple(a - b for a, b in zip(icm(final, prizes), base))


class Checkdown:
    """Forced showdown after preflop. Sampled boards are a continuation approximation."""
    def __init__(self, *, board=(), samples=200, seed=0, max_exact=100000,
                 rake_rate=Fraction(0), rake_cap=0, prizes=None):
        validate(board)
        if len(board) > 5 or samples is not None and samples <= 0:
            raise ValueError("invalid continuation")
        self.board, self.samples, self.seed = tuple(board), samples, seed
        self.max_exact, self.rate, self.cap, self.prizes = max_exact, rake_rate, rake_cap, prizes

    def specification(self):
        return {"type": "forced_showdown", "board": list(self.board),
                "samples": self.samples, "seed": self.seed, "max_exact": self.max_exact,
                "rake_rate": str(self.rate), "rake_cap": self.cap, "prizes": self.prizes,
                "fixed_board_interpretation": "conditional experiment"}

    @lru_cache(maxsize=4096)
    def outcomes(self, hands, folded, dead=()):
        known = self.board + tuple(c for h in hands for c in h) + tuple(c for h in dead for c in h)
        validate(known)
        rest = [c for c in DECK if c not in known]
        missing = 5 - len(self.board)
        count = math.comb(len(rest), missing)
        if self.samples is None or missing == 0:
            if count > self.max_exact:
                raise ValueError("exact board enumeration exceeds limit")
            runs = combinations(rest, missing)
        else:
            seed = int.from_bytes(hashlib.sha256(repr((self.seed, hands, self.board, dead)).encode()).digest()[:8], "big")
            rng = random.Random(seed)
            runs = (rng.sample(rest, missing) for _ in range(self.samples))
        counts = {}
        for run in runs:
            board = self.board + tuple(run)
            ranks = tuple(rank7(h + board) if not f else () for h, f in zip(hands, folded))
            # Only relative ordering matters for settlement.
            order = tuple(sorted(set(ranks[i] for i in range(len(hands)) if not folded[i])))
            relative = tuple(order.index(r) if not f else -1 for r, f in zip(ranks, folded))
            counts[relative] = counts.get(relative, 0) + 1
        total = sum(counts.values())
        return tuple((r, n / total) for r, n in counts.items())

    def __call__(self, state, hands, dead=()):
        if sum(not x for x in state.folded) == 1:
            return utility(state, None, self.rate, self.cap, self.prizes)
        out = [0.0] * len(hands)
        for ranks, prob in self.outcomes(hands, state.folded, dead):
            u = utility(state, ranks, self.rate, self.cap, self.prizes)
            for i, value in enumerate(u):
                out[i] += prob * value
        return tuple(out)


def build(stacks, ranges, continuation, *, small_blind=50, big_blind=100, ante=0,
          open_to=(250,), raise_multipliers=(3,), max_raises=2, max_depth=16,
          max_nodes=100000, blocked=(), folded_ranges=(), preflop_grid=None):
    """Compile a finite betting game over exact weighted hole-card combinations."""
    n = len(stacks)
    if len(ranges) != n or max_raises < 0 or max_depth < 1:
        raise ValueError("invalid tree parameters")
    if preflop_grid is not None and max_raises != preflop_grid.max_raises:
        raise ValueError("raise cap differs from preflop grid")
    if hasattr(continuation, "blind") and continuation.blind != big_blind:
        raise ValueError("preflop and postflop big blinds must match")
    excluded = set(blocked) | set(getattr(continuation, "board", ()))
    deals = joint_ranges(tuple(ranges) + tuple(folded_ranges), excluded)
    # Folded-card distributions are marginalized by joint_ranges.
    root = betting.start(stacks, small_blind, big_blind, ante)
    nodes = [{"owner": CHANCE, "edges": []}]
    cuts = set()

    def add(node):
        if len(nodes) >= max_nodes:
            raise ValueError("tree exceeds max_nodes")
        nodes.append(node)
        return len(nodes) - 1

    def visit(s, hands, history, raises, dead):
        if s.closed:
            if hasattr(continuation, "expand"):
                return continuation.expand(s, hands, history, dead, add)
            return add({"owner": TERMINAL, "payoff": list(continuation(s, hands, dead) if dead else continuation(s, hands))})
        if len(history) >= max_depth:
            raise ValueError("depth limit reached before betting closed")
        if raises >= max_raises:
            sizes = ()
            cuts.add((history, "raise_cap"))
        elif preflop_grid is not None:
            sizes = preflop_grid.sizes(raises, s.current)
        elif raises == 0:
            sizes = open_to
        else:
            sizes = tuple(int(Fraction(str(m)) * s.current) for m in raise_multipliers)
        actions = betting.legal(s, sizes)
        if raises >= max_raises:
            actions = [a for a in actions if a[0] != "raise"]
        p = s.turn
        key = str(hands[p]) + "|" + repr(history)
        edges = []
        idx = add({"owner": p, "info": key, "edges": edges})
        for action in actions:
            label = action[0] if action[0] != "raise" else "raise:" + str(action[1])
            child = visit(betting.play(s, action), hands, history + (label,),
                          raises + (action[0] == "raise"), dead)
            edges.append({"action": label, "child": child})
        return idx

    for hands, prob in sorted(deals.items()):
        live, dead = hands[:n], hands[n:]
        idx = visit(root, live, (), 0, dead)
        nodes[0]["edges"].append({"action": repr(hands), "prob": prob, "child": idx})
    spec = {"schema": SCHEMA, "players": n, "nodes": nodes,
            "metadata": {"units": "integer chips", "stacks": list(stacks),
                         "small_blind": small_blind, "big_blind": big_blind, "ante": ante,
                         "open_to": list(open_to), "raise_multipliers": list(raise_multipliers),
                         "max_raises": max_raises, "max_depth": max_depth,
                         "cut_histories": [[list(h), reason] for h, reason in sorted(cuts)],
                         "continuation": (continuation.specification() if hasattr(continuation, "specification") else "caller supplied")}}
    if preflop_grid is not None:
        spec["metadata"]["preflop_grid"] = preflop_grid.specification()
    return spec
