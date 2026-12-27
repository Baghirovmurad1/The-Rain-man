"""Integer-chip preflop betting and terminal settlement."""
from dataclasses import dataclass, replace
from fractions import Fraction


@dataclass(frozen=True)
class State:
    initial: tuple
    stack: tuple
    total: tuple
    street: tuple
    folded: tuple
    acted_at: tuple
    pending: frozenset
    current: int
    last_raise: int
    turn: int
    closed: bool = False


def start(stacks, small_blind=50, big_blind=100, ante=0):
    """Seats are SB, BB, then clockwise, with the button last (SB in HU)."""
    n = len(stacks)
    if n < 2 or any(type(x) is not int or x <= 0 for x in stacks):
        raise ValueError("positive integer stacks required")
    if not 0 < small_blind <= big_blind or ante < 0:
        raise ValueError("invalid blinds or ante")
    stack, total, street = list(stacks), [0]*n, [0]*n
    def post(i, amount, live):
        paid = min(stack[i], amount)
        stack[i] -= paid
        total[i] += paid
        if live:
            street[i] += paid
    for i in range(n):
        post(i, ante, False)
    post(0, small_blind, True)
    post(1, big_blind, True)
    s = State(tuple(stacks), tuple(stack), tuple(total), tuple(street), (False,)*n,
              (None,)*n, frozenset(i for i in range(n) if stack[i]),
              big_blind, big_blind, 0)
    return advance(s, (1 if n == 2 else 1))


def bounds(s, p=None):
    p = s.turn if p is None else p
    if s.closed or p != s.turn or p not in s.pending:
        raise ValueError("player cannot act")
    owed = max(0, s.current - s.street[p])
    last = s.acted_at[p]
    reopened = last is None or last == 0 or s.current - last >= s.last_raise
    opponent_can_call = any(i != p and not s.folded[i] and s.stack[i] > 0
                            for i in range(len(s.stack)))
    maximum = s.street[p] + s.stack[p]
    minimum = s.current + s.last_raise
    can_raise = reopened and opponent_can_call and maximum > s.current
    return owed, minimum, maximum, can_raise


def legal(s, raise_to=()):
    owed, minimum, maximum, can_raise = bounds(s)
    out = [("fold", 0)] if owed else []
    out.append(("call", min(owed, s.stack[s.turn])))
    if can_raise:
        amounts = {int(x) for x in raise_to if int(x) == x and minimum <= x <= maximum}
        amounts.add(maximum)
        out.extend(("raise", x) for x in sorted(amounts))
    return out


def advance(s, after):
    n = len(s.stack)
    live = [i for i in range(n) if not s.folded[i]]
    pending = {i for i in s.pending if i in live and s.stack[i] > 0}
    capable = [i for i in live if s.stack[i] > 0]
    if len(live) <= 1:
        pending.clear()
    elif len(capable) == 1 and s.street[capable[0]] >= s.current:
        pending.clear()
    if not pending:
        # Return the uncalled part of the highest live street contribution.
        order = sorted(range(n), key=lambda i: s.street[i], reverse=True)
        top, second = order[:2]
        refund = s.street[top] - s.street[second]
        if refund:
            stack, total, street = list(s.stack), list(s.total), list(s.street)
            stack[top] += refund
            total[top] -= refund
            street[top] -= refund
            s = replace(s, stack=tuple(stack), total=tuple(total), street=tuple(street))
        return replace(s, pending=frozenset(), turn=-1, closed=True)
    p = next((after + k) % n for k in range(1, n+1) if (after + k) % n in pending)
    return replace(s, pending=frozenset(pending), turn=p)


def play(s, action):
    p = s.turn
    owed, minimum, maximum, can_raise = bounds(s)
    kind, amount = action
    stack, total, street = list(s.stack), list(s.total), list(s.street)
    folded, acted = list(s.folded), list(s.acted_at)
    current, last_raise = s.current, s.last_raise
    pending = set(s.pending)
    pending.discard(p)
    if kind == "fold" and owed and amount == 0:
        folded[p] = True
    elif kind == "call" and amount == min(owed, stack[p]):
        stack[p] -= amount
        total[p] += amount
        street[p] += amount
    elif kind == "raise" and can_raise and type(amount) is int and current < amount <= maximum:
        if amount < minimum and amount != maximum:
            raise ValueError("underraise must be all-in")
        increment = amount - current
        if increment >= last_raise:
            last_raise = increment
        paid = amount - street[p]
        stack[p] -= paid
        total[p] += paid
        street[p] = amount
        current = amount
        pending.update(i for i in range(len(stack)) if i != p and not folded[i]
                       and stack[i] > 0 and street[i] < current)
    else:
        raise ValueError("illegal action")
    acted[p] = current
    nxt = State(s.initial, tuple(stack), tuple(total), tuple(street), tuple(folded),
                tuple(acted), frozenset(pending), current, last_raise, p)
    return advance(nxt, p)


def pots(s):
    """Return (amount, eligible seats) for each contribution layer."""
    out, prev = [], 0
    for level in sorted(set(s.total) - {0}):
        contributors = [i for i, x in enumerate(s.total) if x >= level]
        eligible = tuple(i for i in contributors if not s.folded[i])
        amount = (level - prev) * len(contributors)
        if not eligible:
            raise ValueError("pot without eligible player")
        out.append((amount, eligible))
        prev = level
    return out


def settle(s, ranks=None, rake_rate=Fraction(0), rake_cap=0):
    """Net chip payoffs. Rake is taken from main pot first, floored once."""
    if not s.closed:
        raise ValueError("betting must be closed")
    if not 0 <= rake_rate <= 1 or rake_cap < 0:
        raise ValueError("invalid rake")
    layers = pots(s)
    gross = sum(x for x, _ in layers)
    rake = min(int(gross * rake_rate), rake_cap) if rake_cap else int(gross * rake_rate)
    remaining_rake = rake
    payout = [0]*len(s.stack)
    # Odd chips go clockwise starting at the seat left of the button.
    for amount, eligible in layers:
        take = min(amount, remaining_rake)
        amount -= take
        remaining_rake -= take
        if len(eligible) == 1:
            winners = eligible
        else:
            if ranks is None:
                raise ValueError("showdown ranks required")
            best = max(ranks[i] for i in eligible)
            winners = tuple(i for i in eligible if ranks[i] == best)
        share, odd = divmod(amount, len(winners))
        for j, i in enumerate(sorted(winners, key=lambda i: (i - (1 if len(s.stack) == 2 else 0)) % len(s.stack))):
            payout[i] += share + (j < odd)
    net = tuple(payout[i] - s.total[i] for i in range(len(payout)))
    assert sum(net) + rake == 0
    return net, rake
