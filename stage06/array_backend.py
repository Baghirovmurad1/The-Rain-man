"""Depth-batched array traversal. NumPy reference and optional CuPy device."""
import numpy as np
from .game import CHANCE, TERMINAL


class ArrayTraversal:
    def __init__(self, game, xp=np, dtype=None):
        self.g, self.xp = game, xp
        self.dtype = dtype or xp.float64
        g = game
        source = np.repeat(np.arange(len(g.owner)), np.diff(g.offsets))
        depth = np.zeros(len(g.owner), dtype=np.int32)
        for i in range(len(g.owner)):
            a, b = g.offsets[i:i+2]
            depth[g.children[a:b]] = depth[i] + 1
        self.levels = []
        for d in range(int(depth.max())):
            edges = np.flatnonzero(depth[source] == d)
            if len(edges):
                self.levels.append(tuple(xp.asarray(x) for x in
                    (source[edges], g.children[edges], g.slots[edges], g.chance[edges])))
        self.owner = xp.asarray(g.owner)
        self.payoff = xp.asarray(g.payoff, dtype=self.dtype)
        self.info_owner = xp.asarray(g.info_owner)
        first = np.full(len(g.keys), -1, dtype=np.int32)
        for i, ii in enumerate(g.info):
            if ii >= 0 and first[ii] < 0:
                first[ii] = i
        self.first = xp.asarray(first)

    def traverse(self, policy, player):
        xp = self.xp
        policy = xp.asarray(policy, dtype=self.dtype)
        n = len(self.g.owner)
        value = xp.where(self.owner == TERMINAL, self.payoff[:, player], 0).astype(self.dtype)
        def probabilities(src, slots, chance):
            return xp.where(self.owner[src] == CHANCE, chance, policy[xp.maximum(slots, 0)])
        for src, child, slots, chance in reversed(self.levels):
            prob = probabilities(src, slots, chance)
            xp.add.at(value, src, prob * value[child])
        cf, own = xp.zeros(n, dtype=self.dtype), xp.zeros(n, dtype=self.dtype)
        cf[0] = own[0] = 1
        delta = xp.zeros(self.g.nslots, dtype=self.dtype)
        for src, child, slots, chance in self.levels:
            prob = probabilities(src, slots, chance)
            mine = self.owner[src] == player
            cf[child] = cf[src] * xp.where(mine, 1, prob)
            own[child] = own[src] * xp.where(mine, prob, 1)
            selected = xp.where(mine)[0]
            xp.add.at(delta, slots[selected],
                      cf[src[selected]] * (value[child[selected]] - value[src[selected]]))
        at = xp.where(self.info_owner == player, own[self.first], -1)
        return delta, at, value[0]
