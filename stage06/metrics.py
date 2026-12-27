"""Exact information-set best responses for finite perfect-recall trees."""
from functools import lru_cache
import numpy as np
from .game import CHANCE, TERMINAL


def check_policy(g, policy):
    if policy.shape != (g.nslots,) or not np.isfinite(policy).all() or (policy < 0).any():
        raise ValueError("invalid policy")
    if not np.allclose(np.add.reduceat(policy, g.info_offsets[:-1]), 1, rtol=0, atol=1e-12):
        raise ValueError("policy is not normalized")


def probabilities(g, policy, node):
    a, b = g.offsets[node:node+2]
    if g.owner[node] == CHANCE:
        return g.chance[a:b]
    return policy[g.slots[a:b]]


def evaluate(g, policy):
    check_policy(g, policy)
    values = np.zeros_like(g.payoff)
    for i in range(len(g.owner)-1, -1, -1):
        if g.owner[i] == TERMINAL:
            values[i] = g.payoff[i]
        else:
            a, b = g.offsets[i:i+2]
            values[i] = probabilities(g, policy, i) @ values[g.children[a:b]]
    return values[0]


def best_response(g, policy, player):
    check_policy(g, policy)
    if not 0 <= player < g.players:
        raise ValueError("invalid player")
    cf = np.zeros(len(g.owner))
    cf[0] = 1
    members = [[] for _ in g.keys]
    for i, p in enumerate(g.owner):
        if p == TERMINAL:
            continue
        a, b = g.offsets[i:i+2]
        if p == player:
            members[g.info[i]].append(i)
            weights = np.ones(b-a)
        else:
            weights = probabilities(g, policy, i)
        cf[g.children[a:b]] = cf[i] * weights

    @lru_cache(None)
    def action(ii):
        start, end = g.info_offsets[ii:ii+2]
        scores = np.zeros(end-start)
        for i in members[ii]:
            a, b = g.offsets[i:i+2]
            scores += cf[i] * np.array([value(int(c)) for c in g.children[a:b]])
        return int(np.argmax(scores))

    @lru_cache(None)
    def value(i):
        p = g.owner[i]
        if p == TERMINAL:
            return float(g.payoff[i, player])
        a, b = g.offsets[i:i+2]
        cs = g.children[a:b]
        if p == player:
            return value(int(cs[action(int(g.info[i]))]))
        return sum(float(w) * value(int(c)) for w, c in zip(probabilities(g, policy, i), cs))

    return value(0)


def quality(g, policy, *, zero_sum=False):
    ev = evaluate(g, policy)
    br = np.array([best_response(g, policy, p) for p in range(g.players)])
    gains = br - ev
    if (gains < -1e-9).any():
        raise ArithmeticError("negative deviation gain")
    out = dict(values=ev.tolist(), best_responses=br.tolist(),
               deviation_gains=gains.tolist(), nash_conv=float(gains.sum()),
               max_deviation=float(gains.max()), deviation_class="all behavioral strategies in compiled tree")
    if zero_sum:
        if g.players != 2 or not np.allclose(g.payoff[g.owner == TERMINAL].sum(axis=1), 0, atol=1e-12):
            raise ValueError("exploitability normalization requires two-player zero-sum payoffs")
        out["exploitability"] = float(gains.sum() / 2)
    return out


def reference_update(g, policy, player):
    """Independent recursive Python traversal for checking native deltas."""
    delta = np.zeros(g.nslots)
    reach = np.full(len(g.keys), -1.0)

    def visit(i, cf, own):
        p = g.owner[i]
        if p == TERMINAL:
            return g.payoff[i, player]
        a, b = g.offsets[i:i+2]
        cs = g.children[a:b]
        probs = probabilities(g, policy, i)
        if p == player:
            ii = g.info[i]
            if reach[ii] < 0:
                reach[ii] = own
            values = [visit(int(c), cf, own * w) for c, w in zip(cs, probs)]
            v = float(np.dot(probs, values))
            for j, x in enumerate(values):
                delta[g.slots[a+j]] += cf * (x-v)
            return v
        return sum(w * visit(int(c), cf*w, own) for c, w in zip(cs, probs))

    v = visit(0, 1.0, 1.0)
    return delta, reach, v
