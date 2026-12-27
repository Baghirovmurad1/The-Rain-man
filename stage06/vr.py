"""Outcome-sampling CFR with control variates and exact averaging pass."""
import numpy as np
from .game import CHANCE, TERMINAL
from .cpu import regret_policy
from .metrics import probabilities


def exact_baseline(g, policy, player):
    """Oracle action values for fixed-policy tests."""
    val = np.zeros(len(g.owner))
    base = np.zeros(len(g.children))
    for i in range(len(g.owner)-1, -1, -1):
        if g.owner[i] == TERMINAL:
            val[i] = g.payoff[i, player]
        else:
            a, b = g.offsets[i:i+2]
            base[a:b] = val[g.children[a:b]]
            val[i] = probabilities(g, policy, i) @ base[a:b]
    return base, val[0]


def sample_update(g, policy, player, rng, baseline, epsilon=.6, forced=None):
    """One unbiased outcome-sampling update conditional on a frozen baseline."""
    if not 0 < epsilon <= 1:
        raise ValueError("exploration must be in (0, 1]")
    delta = np.zeros(g.nslots)
    observed = []
    path_probability = 1.0
    def visit(i, cf, sample_reach):
        nonlocal path_probability
        p = g.owner[i]
        if p == TERMINAL:
            return g.payoff[i, player]
        a, b = g.offsets[i:i+2]
        pi = probabilities(g, policy, i)
        q = pi if p == CHANCE else (1-epsilon)*pi + epsilon/len(pi)
        j = int(next(forced)) if forced is not None else int(rng.choice(len(q), p=q))
        if not 0 <= j < len(q) or q[j] <= 0:
            raise ValueError("invalid forced path")
        path_probability *= q[j]
        child_cf = cf if p == player else cf * pi[j]
        child = visit(int(g.children[a+j]), child_cf, sample_reach*q[j])
        estimates = baseline[a:b].copy()
        estimates[j] += (child - estimates[j]) / q[j]
        v = float(pi @ estimates)
        if p == player:
            delta[g.slots[a:b]] += (cf / sample_reach) * (estimates - v)
        observed.append((a+j, float(child)))
        return v
    value = visit(0, 1.0, 1.0)
    return delta, value, observed, path_probability


def own_reach(g, policy, player):
    r = np.zeros(len(g.owner))
    at = np.full(len(g.keys), -1.0)
    r[0] = 1
    for i, p in enumerate(g.owner):
        if p == TERMINAL:
            continue
        a, b = g.offsets[i:i+2]
        if p == player:
            at[g.info[i]] = r[i]
            probs = probabilities(g, policy, i)
        else:
            probs = np.ones(b-a)
        r[g.children[a:b]] = r[i] * probs
    return at


class OutcomeSolver:
    """Experimental solver. Full-tree own-reach averaging is included in timing."""
    def __init__(self, game, seed=0, learned_baseline=True, rate=.1):
        self.game = game
        self.rng = np.random.default_rng(seed)
        self.regrets = np.zeros(game.nslots)
        self.sums = np.zeros(game.nslots)
        self.base = np.zeros((game.players, len(game.children)))
        self.learned, self.rate = learned_baseline, rate

    def step(self):
        g = self.game
        for p in range(g.players):
            policy = regret_policy(g, self.regrets)
            reach = own_reach(g, policy, p)
            for i in np.flatnonzero(g.info_owner == p):
                a, b = g.info_offsets[i:i+2]
                self.sums[a:b] += reach[i] * policy[a:b]
            delta, _, seen, _ = sample_update(g, policy, p, self.rng, self.base[p])
            self.regrets += delta
            if self.learned:
                for edge, value in seen:
                    self.base[p, edge] += self.rate * (value - self.base[p, edge])

    def average(self):
        g = self.game
        den = np.repeat(np.add.reduceat(self.sums, g.info_offsets[:-1]), np.diff(g.info_offsets))
        return np.divide(self.sums, den, out=g.uniform(), where=den > 0)
