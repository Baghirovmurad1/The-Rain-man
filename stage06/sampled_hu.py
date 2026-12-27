"""External-sampling MCCFR for restricted HU NLHE with sampled public runouts.

Private deals are sampled from the compatible weighted range distribution.
Each deal samples uniformly from its compatible listed runouts. Only revealed
cards enter information keys. Regret updates use vanilla regret matching.
"""
from dataclasses import dataclass, replace
from functools import lru_cache
import random

from . import betting
from .cards import joint_ranges, rank_board, validate
from .strategic import board_label


@dataclass
class Entry:
    actions: tuple
    regrets: list
    average: list


def regret_probs(regrets):
    positive = [max(0.0, x) for x in regrets]
    total = sum(positive)
    return [x / total for x in positive] if total else [1 / len(positive)] * len(positive)


def draw_index(weights, rng):
    u = rng.random() * sum(weights)
    for i, w in enumerate(weights):
        u -= w
        if u < 0:
            return i
    return len(weights) - 1


@lru_cache(maxsize=200000)
def hand_rank(hand, board):
    return rank_board(hand, board)


class SampledHU:
    def __init__(self, ranges, boards, *, stacks=(100, 100), small_blind=5,
                 big_blind=10, open_to=(25,), max_raises=1,
                 pot_bets=(0.5, 1.0), max_bets=1, seed=0, preflop_grid=None):
        if len(ranges) != 2 or len(stacks) != 2 or max_raises < 0 or max_bets < 0:
            raise ValueError("invalid HU configuration")
        if preflop_grid is not None and max_raises != preflop_grid.max_raises:
            raise ValueError("raise cap differs from preflop grid")
        self.preflop_grid = preflop_grid
        self.root = betting.start(stacks, small_blind, big_blind)
        self.bb = big_blind
        self.open_to = tuple(open_to)
        self.max_raises = max_raises
        self.pot_bets = tuple(pot_bets)
        if any(x <= 0 for x in self.pot_bets):
            raise ValueError("positive bet sizes required")
        self.max_bets = max_bets
        canonical = []
        for b in boards:
            b = tuple(b)
            validate(b)
            if len(b) != 5:
                raise ValueError("five-card runouts required")
            canonical.append(tuple(sorted(b[:3])) + b[3:])
        if not canonical or len(set(canonical)) != len(canonical):
            raise ValueError("distinct runouts required")
        self.boards = tuple(canonical)
        deals = joint_ranges(ranges)
        self.hands = tuple(deals)
        self.deal_weights = tuple(deals.values())
        self.compatible = tuple(tuple(i for i, b in enumerate(self.boards)
                                      if not set(h[0] + h[1]).intersection(b))
                                for h in self.hands)
        if any(not indices for indices in self.compatible):
            raise ValueError("a private deal has no compatible runout")
        self.rng = random.Random(seed)
        self.entries = {}
        self.iterations = 0
        self.seen_boards = set()
        self.deal_draws = 0

    @lru_cache(maxsize=100000)
    def actions(self, state, street, raises):
        if street == 0:
            sizes = (self.preflop_grid.sizes(raises, state.current) if self.preflop_grid is not None
                     else self.open_to if raises == 0 else (3 * state.current,))
            cap = self.max_raises
        else:
            sizes = (tuple(max(self.bb, int(sum(state.total) * f)) for f in self.pot_bets)
                     if state.current == 0 else (3 * state.current,))
            cap = self.max_bets
        actions = betting.legal(state, sizes)
        if raises >= cap:
            actions = [a for a in actions if a[0] != "raise"]
        return tuple(actions)

    @lru_cache(maxsize=200000)
    def transition(self, state, street, raises, action):
        nxt = betting.play(state, action)
        count = raises + (action[0] == "raise")
        if not nxt.closed:
            return nxt, street, count, False, False
        live = sum(not f for f in nxt.folded)
        chips = sum(not f and x > 0 for f, x in zip(nxt.folded, nxt.stack))
        if live == 1 or street == 3 or chips < 2:
            return nxt, street, count, True, False
        pending = frozenset(i for i in range(2) if not nxt.folded[i] and nxt.stack[i] > 0)
        new = replace(nxt, street=(0, 0), acted_at=(None, None), pending=pending,
                      current=0, last_raise=self.bb, turn=1, closed=False)
        return new, street + 1, 0, False, True

    @staticmethod
    def label(action):
        return action[0] if action[0] != "raise" else "raise:" + str(action[1])

    @staticmethod
    def reveal(board, street):
        return board_label(board[:3] if street == 1 else board[street+1:street+2])

    def entry(self, player, hand, history, actions):
        key = (player, str(hand) + "|" + repr(history))
        labels = tuple(self.label(a) for a in actions)
        if key not in self.entries:
            self.entries[key] = Entry(labels, [0.0]*len(actions), [0.0]*len(actions))
        e = self.entries[key]
        if e.actions != labels:
            raise ValueError("inconsistent legal actions")
        return key, e

    @staticmethod
    def payoff(state, hands, board, player):
        ranks = None
        if sum(not f for f in state.folded) > 1:
            ranks = tuple(hand_rank(h, board) for h in hands)
        net, _ = betting.settle(state, ranks)
        return float(net[player])

    def sample_deal(self):
        i = draw_index(self.deal_weights, self.rng)
        board = self.boards[self.rng.choice(self.compatible[i])]
        self.seen_boards.add(board)
        self.deal_draws += 1
        return self.hands[i], board

    def sample_update(self, player, hands=None, board=None):
        """Return sampled regret and average increments before applying them."""
        if player not in (0, 1):
            raise ValueError("HU player required")
        if hands is None or board is None:
            hands, board = self.sample_deal()
        delta, average = {}, {}

        def visit(state, street, raises, history):
            p = state.turn
            actions = self.actions(state, street, raises)
            key, entry = self.entry(p, hands[p], history, actions)
            probs = regret_probs(entry.regrets)

            def child(action):
                nxt, st, nr, terminal, reveal = self.transition(state, street, raises, action)
                if terminal:
                    return self.payoff(nxt, hands, board, player)
                hist = history + (self.label(action),)
                if reveal:
                    hist += (self.reveal(board, st),)
                return visit(nxt, st, nr, hist)

            if p == player:
                values = [child(a) for a in actions]
                value = sum(w * v for w, v in zip(probs, values))
                inc = delta.setdefault(key, [0.0] * len(actions))
                for j, v in enumerate(values):
                    inc[j] += v - value
                return value
            acc = average.setdefault(key, [0.0] * len(actions))
            for j, w in enumerate(probs):
                acc[j] += w
            return child(actions[draw_index(probs, self.rng)])

        value = visit(self.root, 0, 0, ())
        return delta, average, value

    def step(self):
        for player in (0, 1):
            delta, average, _ = self.sample_update(player)
            for key, inc in delta.items():
                row = self.entries[key].regrets
                for j, x in enumerate(inc):
                    row[j] += x
            for key, inc in average.items():
                row = self.entries[key].average
                for j, x in enumerate(inc):
                    row[j] += x
        self.iterations += 1

    def average_policy(self, key, actions):
        entry = self.entries.get(key)
        if entry is None:
            return [1 / len(actions)] * len(actions)
        if entry.actions != tuple(actions):
            raise ValueError("policy action mismatch")
        total = sum(entry.average)
        return [x / total for x in entry.average] if total else [1 / len(actions)] * len(actions)

    def policy_for(self, game):
        import numpy as np
        from .metrics import check_policy
        out = game.uniform()
        for i, key in enumerate(game.keys):
            if key in self.entries:
                a, b = game.info_offsets[i:i+2]
                out[a:b] = self.average_policy(key, game.actions[i])
        check_policy(game, out)
        return out

    def current_policy_for(self, game):
        """Regret-matched current behavior, with uniform unseen information sets."""
        from .metrics import check_policy
        out = game.uniform()
        for i, key in enumerate(game.keys):
            entry = self.entries.get(key)
            if entry is not None:
                if entry.actions != tuple(game.actions[i]):
                    raise ValueError("policy action mismatch")
                a, b = game.info_offsets[i:i+2]
                out[a:b] = regret_probs(entry.regrets)
        check_policy(game, out)
        return out

    def preflop_rows(self):
        out = []
        for key, entry in sorted(self.entries.items()):
            player, info = key
            if "board:" not in info and sum(entry.average) > 0:
                out.append([player, info, list(entry.actions), self.average_policy(key, entry.actions)])
        return out

    def clear_caches(self):
        self.actions.cache_clear()
        self.transition.cache_clear()
