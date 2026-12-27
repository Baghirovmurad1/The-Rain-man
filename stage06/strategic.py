"""Joint HU preflop/postflop game with an explicit, restricted public runout set.

A runout is an ordered five-card board (flop order is immaterial). Given a
private deal, compatible listed runouts have equal probability. Decisions see
only the revealed prefix and the public betting history.
"""
from dataclasses import replace
from fractions import Fraction
from functools import lru_cache

from . import betting
from .cards import validate, rank_board
from .game import CHANCE, TERMINAL
from .preflop import utility


def board_label(cards):
    """Public action label for one street's newly revealed cards."""
    return "board:" + repr(tuple(cards))


@lru_cache(maxsize=65536)
def _rank(hand, board):
    return rank_board(hand, board)


class StrategicHU:
    """Explicit strategic continuation for a finite set of public runouts.

    Sizing uses total street commitments. Fractional pot bets are rounded
    down to integer chips and the minimum legal bet is enforced by betting.
    All-in is available within the raise cap. No private dead-card ranges.
    """
    def __init__(self, runouts, *, big_blind=100, pot_fractions=("1/2",),
                 raise_multipliers=(3,), max_bets=1, rake_rate=Fraction(0),
                 rake_cap=0, prizes=None):
        boards = []
        for raw in runouts:
            raw = tuple(raw)
            validate(raw)
            if len(raw) != 5:
                raise ValueError("each runout must contain five distinct cards")
            boards.append(tuple(sorted(raw[:3])) + raw[3:])
        if not boards or len(set(boards)) != len(boards):
            raise ValueError("nonempty distinct runouts required")
        if type(big_blind) is not int or big_blind <= 0 or type(max_bets) is not int or max_bets < 0:
            raise ValueError("invalid blind or bet cap")
        self.fractions = tuple(Fraction(str(x)) for x in pot_fractions)
        self.multipliers = tuple(Fraction(str(x)) for x in raise_multipliers)
        if any(x <= 0 for x in self.fractions) or any(x <= 1 for x in self.multipliers):
            raise ValueError("invalid sizing")
        self.rate, self.cap = Fraction(rake_rate), rake_cap
        if not 0 <= self.rate <= 1 or type(rake_cap) is not int or rake_cap < 0:
            raise ValueError("invalid rake")
        if prizes is not None and self.rate:
            raise ValueError("ICM with rake is outside this model")
        self.boards = tuple(boards)
        self.blind, self.max_bets, self.prizes = big_blind, max_bets, prizes

    def specification(self):
        return {"type": "strategic_hu_explicit_runouts/1",
                "runouts": self.boards, "big_blind": self.blind,
                "pot_fractions": [str(x) for x in self.fractions],
                "raise_multipliers": [str(x) for x in self.multipliers],
                "max_bets_per_street": self.max_bets,
                "rake_rate": str(self.rate), "rake_cap": self.cap,
                "prizes": self.prizes,
                "chance": "uniform over compatible listed runouts conditional on private deal",
                "units": "integer chips or ICM prize units"}

    def expand(self, state, hands, history, dead, add):
        if len(hands) != 2 or dead:
            raise ValueError("strategic continuation supports HU without extra dead ranges")
        if not state.closed:
            raise ValueError("preflop betting must be closed")
        # The preflop tree and continuation must use the same blind.
        known = set(hands[0] + hands[1])
        boards = tuple(b for b in self.boards if not known.intersection(b))
        if not boards:
            raise ValueError("private deal has no compatible listed runout")

        def terminal(s, board=()):
            ranks = None
            if sum(not x for x in s.folded) > 1:
                ranks = tuple(_rank(h, board) for h in hands)
            pay = utility(s, ranks, self.rate, self.cap, self.prizes)
            return add({"owner": TERMINAL, "payoff": list(pay)})

        def reveal(s, board, possible, hist):
            if sum(not x for x in s.folded) == 1:
                return terminal(s)
            if len(board) == 5:
                return terminal(s, board)
            end = 3 if not board else len(board) + 1
            groups = {}
            for runout in possible:
                groups.setdefault(runout[len(board):end], []).append(runout)
            edges = []
            idx = add({"owner": CHANCE, "edges": edges})
            for new, group in sorted(groups.items()):
                h = hist + (board_label(new),)
                b = board + new
                # With at most one player holding chips, the remaining board
                # is dealt directly through the same chance mechanism.
                if sum(not f and x > 0 for f, x in zip(s.folded, s.stack)) < 2:
                    child = reveal(s, b, group, h)
                else:
                    pending = frozenset(i for i in range(2) if not s.folded[i] and s.stack[i] > 0)
                    street = replace(s, street=(0, 0), acted_at=(None, None),
                                     pending=pending, current=0, last_raise=self.blind,
                                     turn=1, closed=False)
                    child = act(street, b, group, h, 0)
                edges.append({"action": board_label(new), "prob": len(group)/len(possible),
                              "child": child})
            return idx

        def act(s, board, possible, hist, bets):
            pot = sum(s.total)
            if bets >= self.max_bets:
                sizes = ()
            elif s.current == 0:
                sizes = tuple(max(self.blind, int(pot * f)) for f in self.fractions)
            else:
                sizes = tuple(int(s.current * m) for m in self.multipliers)
            actions = betting.legal(s, sizes)
            if bets >= self.max_bets:
                actions = [a for a in actions if a[0] != "raise"]
            edges = []
            idx = add({"owner": s.turn, "info": str(hands[s.turn]) + "|" + repr(hist),
                       "edges": edges})
            for action in actions:
                label = action[0] if action[0] != "raise" else "raise:" + str(action[1])
                nxt = betting.play(s, action)
                h = hist + (label,)
                if nxt.closed:
                    child = reveal(nxt, board, possible, h)
                else:
                    child = act(nxt, board, possible, h, bets + (action[0] == "raise"))
                edges.append({"action": label, "child": child})
            return idx

        return reveal(state, (), boards, history)
