"""Vectorized exact best responses for equal-depth information sets.

The general recursive implementation in metrics.py remains the reference.
"""
import numpy as np

from .game import CHANCE, TERMINAL
from .metrics import check_policy


class LayeredMetrics:
    def __init__(self, game):
        self.game = g = game
        depth = np.zeros(len(g.owner), dtype=np.int32)
        for i in range(len(g.owner)):
            a, b = g.offsets[i:i+2]
            depth[g.children[a:b]] = depth[i] + 1
        info_depth = np.full(len(g.keys), -1, dtype=np.int32)
        for i in np.flatnonzero(g.owner >= 0):
            k = g.info[i]
            if info_depth[k] not in (-1, depth[i]):
                raise ValueError("information set spans multiple depths")
            info_depth[k] = depth[i]
        self.layers = []
        for d in range(int(depth.max()) + 1):
            nodes = np.flatnonzero(depth == d)
            counts = g.offsets[nodes+1] - g.offsets[nodes]
            if not counts.sum():
                continue
            local = np.repeat(np.arange(len(nodes)), counts)
            parents = nodes[local]
            edges = np.concatenate([np.arange(g.offsets[i], g.offsets[i+1])
                                    for i in nodes if g.offsets[i] < g.offsets[i+1]])
            self.layers.append((nodes, local, parents, g.children[edges],
                                g.slots[edges], g.chance[edges], g.owner[parents],
                                counts > 0))
        self.term = np.flatnonzero(g.owner == TERMINAL)
        self.slot_ids = np.arange(g.nslots)
        self.slot_info = np.repeat(np.arange(len(g.keys)), np.diff(g.info_offsets))

    @staticmethod
    def weights(policy, slots, chance):
        w = chance.copy()
        decision = slots >= 0
        w[decision] = policy[slots[decision]]
        return w

    def evaluate(self, policy):
        g = self.game
        check_policy(g, policy)
        values = np.zeros_like(g.payoff)
        values[self.term] = g.payoff[self.term]
        for nodes, local, parents, children, slots, chance, owner, active in reversed(self.layers):
            w = self.weights(policy, slots, chance)
            for p in range(g.players):
                v = np.bincount(local, weights=w * values[children, p], minlength=len(nodes))
                values[nodes[active], p] = v[active]
        return values[0].copy()

    def best_response(self, policy, player):
        g = self.game
        check_policy(g, policy)
        if not 0 <= player < g.players:
            raise ValueError("invalid player")
        cf = np.zeros(len(g.owner))
        cf[0] = 1
        for nodes, local, parents, children, slots, chance, owner, active in self.layers:
            w = self.weights(policy, slots, chance)
            w[owner == player] = 1
            cf[children] = cf[parents] * w
        values = np.zeros(len(g.owner))
        values[self.term] = g.payoff[self.term, player]
        for nodes, local, parents, children, slots, chance, owner, active in reversed(self.layers):
            w = self.weights(policy, slots, chance)
            own = owner == player
            if own.any():
                scores = np.bincount(slots[own], weights=cf[parents[own]] * values[children[own]],
                                     minlength=g.nslots)
                maxima = np.maximum.reduceat(scores, g.info_offsets[:-1])
                candidates = np.where(scores == maxima[self.slot_info], self.slot_ids, g.nslots)
                chosen = np.minimum.reduceat(candidates, g.info_offsets[:-1])
                w[own] = (slots[own] == chosen[g.info[parents[own]]])
            v = np.bincount(local, weights=w * values[children], minlength=len(nodes))
            values[nodes[active]] = v[active]
        return float(values[0])

    def quality(self, policy, *, zero_sum=False):
        g = self.game
        ev = self.evaluate(policy)
        br = np.array([self.best_response(policy, p) for p in range(g.players)])
        gains = br - ev
        if (gains < -1e-9).any():
            raise ArithmeticError("negative deviation gain")
        out = {"values": ev.tolist(), "best_responses": br.tolist(),
               "deviation_gains": gains.tolist(), "nash_conv": float(gains.sum()),
               "max_deviation": float(gains.max()),
               "deviation_class": "all behavioral strategies in compiled tree"}
        if zero_sum:
            if g.players != 2 or not np.allclose(g.payoff[self.term].sum(axis=1), 0, atol=1e-12):
                raise ValueError("exploitability normalization requires two-player zero-sum payoffs")
            out["exploitability"] = float(gains.sum() / 2)
        return out
