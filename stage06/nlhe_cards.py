"""Базовые операции для NLHE: оценка руки, комбинации и префлоп-классы."""
from itertools import combinations

RANKS = "23456789TJQKA"
SUITS = "cdhs"


def parse_card(card):
    card = card.strip()
    if len(card) != 2:
        raise ValueError("карта должна иметь формат 'As', 'Td' или аналогичный")
    rank = RANKS.find(card[0].upper())
    suit = SUITS.find(card[1].lower())
    if rank < 0 or suit < 0:
        raise ValueError("некорректная карта: " + card)
    return rank, suit


def card_text(card):
    rank, suit = card
    return RANKS[rank] + SUITS[suit]


def rank5(cards):
    values = sorted((card[0] for card in cards), reverse=True)
    suits = [card[1] for card in cards]
    flush = len(set(suits)) == 1
    unique = sorted(set(values), reverse=True)
    straight_high = -1
    if len(unique) == 5:
        if unique[0] - unique[-1] == 4:
            straight_high = unique[0]
        elif unique == [12, 3, 2, 1, 0]:
            straight_high = 3

    counts = {}
    for value in values:
        counts[value] = counts.get(value, 0) + 1
    groups = sorted(((count, value) for value, count in counts.items()), reverse=True)
    pattern = tuple(count for count, _ in groups)
    kickers = tuple(value for _, value in groups)

    if flush and straight_high >= 0:
        return (8, straight_high)
    if pattern == (4, 1):
        return (7,) + kickers
    if pattern == (3, 2):
        return (6,) + kickers
    if flush:
        return (5,) + tuple(values)
    if straight_high >= 0:
        return (4, straight_high)
    if pattern == (3, 1, 1):
        return (3,) + kickers
    if pattern == (2, 2, 1):
        return (2,) + kickers
    if pattern == (2, 1, 1, 1):
        return (1,) + kickers
    return (0,) + tuple(values)


def evaluate_7(cards):
    if len(cards) != 7:
        raise ValueError("для оценки NLHE нужно ровно 7 карт")
    return max(rank5(list(hand)) for hand in combinations(cards, 5))


def generate_combos(blocked_cards=()):
    blocked = set(parse_card(card) if isinstance(card, str) else card for card in blocked_cards)
    deck = [(rank, suit) for rank in range(13) for suit in range(4)]
    return [combo for combo in combinations(deck, 2) if not blocked.intersection(combo)]


def hand_class(combo):
    first, second = combo
    if first[0] == second[0]:
        return RANKS[first[0]] * 2
    high, low = sorted((first[0], second[0]), reverse=True)
    suffix = "s" if first[1] == second[1] else "o"
    return RANKS[high] + RANKS[low] + suffix


def preflop_classes():
    classes = []
    for rank in range(12, -1, -1):
        classes.append(RANKS[rank] * 2)
    for high in range(12, -1, -1):
        for low in range(high - 1, -1, -1):
            classes.append(RANKS[high] + RANKS[low] + "s")
            classes.append(RANKS[high] + RANKS[low] + "o")
    return classes


def main():
    royal = [(12, 0), (11, 0), (10, 0), (9, 0), (8, 0)]
    quads = [parse_card(card) for card in ("As", "Ad", "Ah", "Ac", "2d")]
    print("royal_flush_category=", rank5(royal)[0])
    print("quads_category=", rank5(quads)[0])
    print("preflop_combos=", len(generate_combos()))
    print("preflop_classes=", len(preflop_classes()))


if __name__ == "__main__":
    main()
