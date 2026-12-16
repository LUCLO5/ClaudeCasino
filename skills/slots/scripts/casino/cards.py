"""Cards, shuffling and hand ranking. A card is a two-character string: 'As', 'Td'."""
import random
from collections import Counter

rng = random.SystemRandom()
RANKS = "23456789TJQKA"
SUITS = "shdc"
VAL = {r: i + 2 for i, r in enumerate(RANKS)}
GLYPH = {"s": "♠", "h": "♥", "d": "♦", "c": "♣"}
HANDS = ["high card", "a pair", "two pair", "three of a kind", "a straight",
         "a flush", "a full house", "four of a kind", "a straight flush"]


def deck(n=1):
    cards = [r + s for r in RANKS for s in SUITS] * n
    rng.shuffle(cards)
    return cards


def show(cards):
    if isinstance(cards, str):
        cards = [cards]
    return " ".join(("10" if c[0] == "T" else c[0]) + GLYPH[c[1]] for c in cards)


def _straight(vals):
    """Highest card of a five-card straight in a set of values, or 0."""
    v = set(vals)
    if 14 in v:
        v.add(1)
    for hi in range(14, 4, -1):
        if all(x in v for x in range(hi - 4, hi + 1)):
            return hi
    return 0


def rank(cards):
    """Best five-card poker hand from 5 to 7 cards, as a comparable tuple."""
    vals = sorted((VAL[c[0]] for c in cards), reverse=True)
    suits = Counter(c[1] for c in cards)
    suit, n = suits.most_common(1)[0]
    flush = sorted((VAL[c[0]] for c in cards if c[1] == suit), reverse=True) if n >= 5 else None
    if flush:
        hi = _straight(flush)
        if hi:
            return (8, hi)
    groups = sorted(Counter(vals).items(), key=lambda x: (-x[1], -x[0]))
    top, cnt = groups[0]
    if cnt == 4:
        return (7, top, max(v for v in vals if v != top))
    if cnt == 3 and len(groups) > 1 and groups[1][1] >= 2:
        return (6, top, groups[1][0])
    if flush:
        return (5, *flush[:5])
    hi = _straight(vals)
    if hi:
        return (4, hi)
    if cnt == 3:
        return (3, top, *[v for v in vals if v != top][:2])
    if cnt == 2:
        pairs = [v for v, c in groups if c == 2]
        if len(pairs) >= 2:
            a, b = pairs[:2]
            return (2, a, b, max(v for v in vals if v not in (a, b)))
        return (1, top, *[v for v in vals if v != top][:3])
    return (0, *vals[:5])


def hand_name(cards):
    r = rank(cards)
    return "a royal flush" if r == (8, 14) else HANDS[r[0]]


HANDS3 = ["high card", "a pair", "a flush", "a straight", "three of a kind", "a straight flush"]


def rank3(cards):
    """Three-card poker ranking, where a straight beats a flush."""
    v = sorted((VAL[c[0]] for c in cards), reverse=True)
    flush = len({c[1] for c in cards}) == 1
    hi = v[0] if v[0] - 1 == v[1] and v[1] - 1 == v[2] else 3 if v == [14, 3, 2] else 0
    if hi and flush:
        return (5, hi)
    if v[0] == v[2]:
        return (4, v[0])
    if hi:
        return (3, hi)
    if flush:
        return (2, *v)
    if v[0] == v[1]:
        return (1, v[0], v[2])
    if v[1] == v[2]:
        return (1, v[1], v[0])
    return (0, *v)
