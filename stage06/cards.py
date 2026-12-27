"""Suit-aware card and range utilities. Card IDs are rank * 4 + suit."""
from collections import Counter
from itertools import combinations, permutations, product
import math
import random

RANKS = "23456789TJQKA"
SUITS = "cdhs"
DECK = tuple(range(52))


def parse(text):
    if len(text) % 2:
        raise ValueError("incomplete card")
    cards = tuple(RANKS.index(text[i].upper()) * 4 + SUITS.index(text[i+1].lower())
                  for i in range(0, len(text), 2))
    validate(cards)
    return cards


def validate(cards):
    if len(set(cards)) != len(cards) or any(not isinstance(c, int) or not 0 <= c < 52 for c in cards):
        raise ValueError("invalid or duplicate card")


def straight(ranks):
    r = set(ranks)
    if 14 in r:
        r.add(1)
    return next((hi for hi in range(14, 4, -1) if all(x in r for x in range(hi-4, hi+1))), 0)


def rank5(cards):
    """Independent five-card reference, ordered by category then kickers."""
    validate(cards)
    if len(cards) != 5:
        raise ValueError("five cards required")
    ranks = [c // 4 + 2 for c in cards]
    groups = sorted(((n, r) for r, n in Counter(ranks).items()), reverse=True)
    flush = len({c % 4 for c in cards}) == 1
    st = straight(ranks)
    if flush and st:
        return (8, st)
    if groups[0][0] == 4:
        return (7, groups[0][1], groups[1][1])
    if [n for n, _ in groups] == [3, 2]:
        return (6, groups[0][1], groups[1][1])
    if flush:
        return (5, *sorted(ranks, reverse=True))
    if st:
        return (4, st)
    if groups[0][0] == 3:
        return (3, groups[0][1], *sorted((r for n, r in groups if n == 1), reverse=True))
    pairs = sorted((r for n, r in groups if n == 2), reverse=True)
    if len(pairs) == 2:
        return (2, *pairs, next(r for n, r in groups if n == 1))
    if pairs:
        return (1, pairs[0], *sorted((r for n, r in groups if n == 1), reverse=True))
    return (0, *sorted(ranks, reverse=True))


def rank7(cards):
    """Direct seven-card evaluator, independently cross-checked by rank5."""
    validate(cards)
    if len(cards) != 7:
        raise ValueError("seven cards required")
    counts = Counter(c // 4 + 2 for c in cards)
    suits = [[c // 4 + 2 for c in cards if c % 4 == s] for s in range(4)]
    flush = next((sorted(s, reverse=True) for s in suits if len(s) >= 5), [])
    if flush and (st := straight(flush)):
        return (8, st)
    quads = sorted((r for r, n in counts.items() if n == 4), reverse=True)
    if quads:
        return (7, quads[0], max(r for r in counts if r != quads[0]))
    trips = sorted((r for r, n in counts.items() if n >= 3), reverse=True)
    if trips:
        pairs = sorted((r for r, n in counts.items() if n >= 2 and r != trips[0]), reverse=True)
        if pairs:
            return (6, trips[0], pairs[0])
    if flush:
        return (5, *flush[:5])
    if st := straight(counts):
        return (4, st)
    if trips:
        return (3, trips[0], *sorted((r for r in counts if r != trips[0]), reverse=True)[:2])
    pairs = sorted((r for r, n in counts.items() if n >= 2), reverse=True)
    if len(pairs) >= 2:
        return (2, *pairs[:2], max(r for r in counts if r not in pairs[:2]))
    if pairs:
        return (1, pairs[0], *sorted((r for r in counts if r != pairs[0]), reverse=True)[:3])
    return (0, *sorted(counts, reverse=True)[:5])


def rank_board(hole, board):
    cards = tuple(hole) + tuple(board)
    validate(cards)
    if len(cards) != 7:
        raise ValueError("complete board required")
    return rank7(cards)


def normalize_range(weights, blocked=()):
    blocked = set(blocked)
    out = {}
    for hand, w in weights.items():
        hand = tuple(sorted(hand))
        validate(hand)
        if len(hand) != 2 or not math.isfinite(w) or w < 0:
            raise ValueError("invalid range")
        if not blocked.intersection(hand) and w:
            out[hand] = out.get(hand, 0.0) + w
    total = sum(out.values())
    if total <= 0:
        raise ValueError("empty compatible range")
    return {h: w / total for h, w in out.items()}


def joint_ranges(ranges, blocked=(), folded=()):
    """Exact product distribution conditioned on disjoint cards, including folded ranges."""
    fixed = set(blocked)
    choices = [normalize_range(r, fixed) for r in (*ranges, *folded)]
    out = {}
    for deal in product(*(r.items() for r in choices)):
        hands = tuple(h for h, _ in deal)
        flat = [c for h in hands for c in h]
        if len(set(flat)) != len(flat):
            continue
        live = hands[:len(ranges)]
        out[live] = out.get(live, 0.0) + math.prod(w for _, w in deal)
    z = sum(out.values())
    if not z:
        raise ValueError("no compatible joint deal")
    return {h: w / z for h, w in out.items()}


def permute_hand(hand, perm):
    return tuple(sorted((c // 4) * 4 + perm[c % 4] for c in hand))


def suit_symmetries(board, ranges, *, suit_invariant_rules=True):
    """Permutations preserving the board and every weighted range."""
    if not suit_invariant_rules:
        return [(0, 1, 2, 3)]
    board = tuple(board)
    validate(board)
    flop, later = set(board[:3]), board[3:]
    normalized = [normalize_range(r, board) for r in ranges]
    return [p for p in permutations(range(4))
            if set(permute_hand(flop, p)) == flop
            and all(permute_hand((c,), p) == (c,) for c in later)
            and all({permute_hand(h, p): w for h, w in r.items()} == r for r in normalized)]


def equity(h0, h1, board=(), *, samples=None, seed=0, max_exact=100000):
    """Return win/tie/loss probabilities and number of enumerated or sampled boards."""
    known = tuple(h0) + tuple(h1) + tuple(board)
    validate(known)
    if len(h0) != 2 or len(h1) != 2 or len(board) > 5:
        raise ValueError("invalid hold'em state")
    rest = [c for c in DECK if c not in known]
    need = 5 - len(board)
    total = math.comb(len(rest), need)
    if samples is None:
        if total > max_exact:
            raise ValueError(f"{total} boards exceed exact limit {max_exact}")
        runouts = combinations(rest, need)
    else:
        if samples <= 0:
            raise ValueError("positive sample count required")
        rng = random.Random(seed)
        runouts = (rng.sample(rest, need) for _ in range(samples))
    counts = [0, 0, 0]
    for run in runouts:
        a = rank7(tuple(h0) + tuple(board) + tuple(run))
        b = rank7(tuple(h1) + tuple(board) + tuple(run))
        counts[0 if a > b else 1 if a == b else 2] += 1
    n = sum(counts)
    return tuple(x / n for x in counts), n
