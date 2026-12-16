"""Roulette, baccarat, slots, video poker and three card poker."""
import re
from itertools import product
from .. import cards as C
from ..util import BadMove, chips, clean, amount, parse_bets
from .house import House


class BetThenReveal(House):
    """Everyone places bets, then one shared result settles the round."""
    bots_bet = True

    def odds(self, target):
        """Return (name, data) for a valid target or raise BadMove."""
        raise NotImplementedError

    def read(self, move, limit):
        bets = [(a, *self.odds(x)) for a, x in parse_bets(move, limit)]
        if sum(b[0] for b in bets) > limit:
            raise BadMove(f"Those bets add up to more than your limit of {chips(limit)}.")
        return bets

    def start(self, p, t, move):
        bets = self.read(move, p["bankroll"])
        r = self.begin(p, t, sum(b[0] for b in bets))
        r["order"], r["bets"], r["phase"] = self.bots(t), {"you": bets}, "bets"

    def pending(self, t):
        return [] if t["round"]["done"] else self.waiting(t)

    def act(self, p, t, sid, move):
        r = t["round"]
        bets = self.read(move, self.stake(t, sid))
        r["bets"][sid] = bets
        r["risk"][sid] = sum(b[0] for b in bets)
        r["moved"].append(sid)
        return "Bets placed: " + self.bets_text(bets)

    def bets_text(self, bets):
        return ", ".join(f"{chips(a)} on {n}" for a, n, *_ in bets)

    def bet_lines(self, t):
        r = t["round"]
        return [f"{self.name(t, s)}: {self.bets_text(b)}" for s, b in r["bets"].items()
                if s == "you" or r["done"]]


REDS = {1, 3, 5, 7, 9, 12, 14, 16, 18, 19, 21, 23, 25, 27, 30, 32, 34, 36}
OUTSIDE = {
    "red": REDS, "black": set(range(1, 37)) - REDS,
    "odd": set(range(1, 37, 2)), "even": set(range(2, 37, 2)),
    "low": set(range(1, 19)), "high": set(range(19, 37)),
    **{f"dozen {d}": set(range(12 * d - 11, 12 * d + 1)) for d in (1, 2, 3)},
    **{f"column {c}": set(range(c, 37, 3)) for c in (1, 2, 3)}}


def _inside():
    ok = {frozenset([n]) for n in range(37)}
    ok |= {frozenset(x) for x in [(0, 1), (0, 2), (0, 3), (0, 1, 2), (0, 2, 3), (0, 1, 2, 3)]}
    for n in range(1, 37):
        if n % 3:
            ok.add(frozenset([n, n + 1]))
        if n <= 33:
            ok.add(frozenset([n, n + 3]))
            if n % 3:
                ok.add(frozenset([n, n + 1, n + 3, n + 4]))
        if n % 3 == 1:
            ok.add(frozenset([n, n + 1, n + 2]))
            if n <= 31:
                ok.add(frozenset(range(n, n + 6)))
    return ok


INSIDE = _inside()


class Roulette(BetThenReveal):
    """European wheel with a single zero."""
    key, title = "roulette", "Roulette"
    bet_help = ("AMOUNT TARGET, separated by commas. Targets: red, black, odd, even, low, high, "
                "dozen 1-3, column 1-3, a number 0-36, or joined numbers such as 8-9 or 1-2-4-5")

    def odds(self, target):
        x = re.sub(r"\s*\(.*\)$|^number\s+|s$", "", target)
        x = {"1-18": "low", "19-36": "high"}.get(x, x)
        x = re.sub(r"^(1st|first|2nd|second|3rd|third) (dozen|column)$",
                   lambda m: f"{m[2]} {dict(f=1, s=2, t=3).get(m[1][0]) or m[1][0]}", x)
        x = re.sub(r"^(dozen|column)\s*(\d)$", r"\1 \2", x)
        if x in OUTSIDE:
            return x, sorted(OUTSIDE[x])
        if re.fullmatch(r"\d+([-/]\d+)*", x):
            nums = [int(n) for n in re.split(r"[-/]", x)]
            if len(set(nums)) == len(nums) and frozenset(nums) in INSIDE:
                return "-".join(map(str, nums)), nums
        raise BadMove(f"'{target}' isn't a roulette bet. {self.bet_help}")

    def step(self, p, t):
        r = t["round"]
        n = r["spin"] = C.rng.randrange(37)
        for sid, bets in r["bets"].items():
            r["ret"][sid] = sum(a * 36 // len(nums) for a, _, nums in bets if n in nums)
        t.setdefault("last", []).append(n)
        t["last"] = t["last"][-12:]
        r["done"] = True

    def colour(self, n):
        return f"{n} {'green' if n == 0 else 'red' if n in REDS else 'black'}"

    def public(self, p, t):
        r = t["round"]
        lines = self.bet_lines(t)
        if r["done"]:
            lines.insert(0, f"The ball lands on {self.colour(r['spin'])}.")
        elif t.get("last"):
            lines.append("Last spins: " + ", ".join(self.colour(n) for n in t["last"][-8:]))
        return "\n".join(lines)

    def default(self, t, sid):
        return f"{self.stake(t, sid)} red"


def bacc(cards):
    return sum({"A": 1, **{r: 0 for r in "TJQK"}}.get(c[0]) if c[0] in "ATJQK" else int(c[0]) for c in cards) % 10


class Baccarat(BetThenReveal):
    """Eight decks, standard third-card rules, 5% commission on banker, tie pays 8:1."""
    key, title = "baccarat", "Baccarat"
    bet_help = "AMOUNT player, AMOUNT banker or AMOUNT tie"

    def odds(self, target):
        if target not in ("player", "banker", "tie"):
            raise BadMove(f"You can bet on player, banker or tie, not '{target}'.")
        return (target,)

    @staticmethod
    def third(player, banker, draw):
        if max(bacc(player), bacc(banker)) >= 8:
            return
        x = None
        if bacc(player) <= 5:
            player.append(draw())
            x = bacc(player[2:])
        b = bacc(banker)
        if b <= 5 if x is None else (b <= 2 or (b == 3 and x != 8) or (b == 4 and 2 <= x <= 7)
                                     or (b == 5 and 4 <= x <= 7) or (b == 6 and x in (6, 7))):
            banker.append(draw())

    def step(self, p, t):
        r = t["round"]
        if len(t.get("shoe", [])) < 60:
            t["shoe"] = C.deck(8)
        draw = t["shoe"].pop
        pl, bk = [draw(), draw()], [draw(), draw()]
        self.third(pl, bk, draw)
        a, b = bacc(pl), bacc(bk)
        win = "player" if a > b else "banker" if b > a else "tie"
        r.update(player=pl, banker=bk, winner=win, done=True)
        for sid, bets in r["bets"].items():
            for amt, on in bets:
                if on == win:
                    r["ret"][sid] += amt + {"player": amt, "banker": amt * 95 // 100, "tie": amt * 8}[win]
                elif win == "tie":
                    r["ret"][sid] += amt
        t["last"] = (t.get("last", []) + [win])[-12:]

    def public(self, p, t):
        r = t["round"]
        lines = self.bet_lines(t)
        if r["done"]:
            lines[:0] = [f"Player hand: {C.show(r['player'])} = {bacc(r['player'])}",
                         f"Banker hand: {C.show(r['banker'])} = {bacc(r['banker'])}",
                         "It's a tie." if r["winner"] == "tie" else f"{r['winner'].title()} hand wins."]
        elif t.get("last"):
            lines.append("Last results: " + ", ".join(t["last"][-8:]))
        return "\n".join(lines)

    def default(self, t, sid):
        return f"{self.stake(t, sid)} banker"


# symbol -> (weight on each reel, pays for three of a kind, pays for exactly two)
MACHINES = {
    "classic": {"🍒": (6, 5, 2), "🍋": (6, 5, 0), "🔔": (4, 18, 0), "⭐": (3, 40, 0), "7️⃣": (1, 250, 0)},
    "lucky": {"🍒": (5, 5, 1), "🍇": (7, 5, 0), "🔔": (4, 20, 0), "💎": (3, 75, 0), "7️⃣": (1, 777, 0)},
    "jackpot": {"🍒": (6, 4, 1), "🍊": (7, 3, 0), "🔔": (4, 15, 0), "💎": (2, 100, 0), "👑": (1, 2500, 0)}}


def slot_pay(machine, reels):
    m = MACHINES[machine]
    for s, (_, three, two) in m.items():
        n = reels.count(s)
        if n == 3:
            return three
        if n == 2 and two:
            return two
    return 0


def slot_return(machine):
    """Exact long-run payback of a machine, by counting every reel stop."""
    m = MACHINES[machine]
    tot = sum(w for w, *_ in m.values())
    return sum(slot_pay(machine, x) * m[x[0]][0] * m[x[1]][0] * m[x[2]][0] for x in product(m, repeat=3)) / tot**3


class Slots(BetThenReveal):
    key, title = "slots", "Slots"
    bet_help = "AMOUNT classic (small, frequent wins), AMOUNT lucky (in between) or AMOUNT jackpot (rare, huge wins)"

    def read(self, move, limit):
        m = re.sub(r"^(bet|spin)\s*", "", clean(move))
        if m and len(m.split()) == 1:
            m += " classic"
        bets = super().read(m, limit)
        if len(bets) != 1:
            raise BadMove("One machine per spin.")
        return bets

    def odds(self, target):
        x = re.sub(r"\s*machine$", "", target)
        if x not in MACHINES:
            raise BadMove("Pick a machine: classic, lucky or jackpot.")
        return (x,)

    def step(self, p, t):
        r = t["round"]
        r["reels"] = {}
        for sid, [(amt, mach)] in r["bets"].items():
            m = MACHINES[mach]
            reels = C.rng.choices(list(m), [w for w, *_ in m.values()], k=3)
            r["reels"][sid] = reels
            r["ret"][sid] = amt * slot_pay(mach, reels)
        r["done"] = True

    def public(self, p, t):
        r = t["round"]
        if not r["done"]:
            return "\n".join(self.bet_lines(t))
        return "\n".join(f"{self.name(t, s)} on {r['bets'][s][0][1]}: [ {' | '.join(x)} ] pays {chips(r['ret'][s])}"
                         for s, x in r["reels"].items())

    def default(self, t, sid):
        return f"{self.stake(t, sid)} classic"


class OwnHand(House):
    """Everyone gets a private hand and makes one decision about it."""

    def pending(self, t):
        r = t["round"]
        if r["done"]:
            return []
        w = self.waiting(t)
        return ["you"] if "you" in w else w

    def view(self, p, t, sid):
        return f"Your hand: {self.cards_text(t['round']['hands'][sid])}"

    def cards_text(self, cards):
        return C.show(cards)


VP_PAYS = {8: 50, 7: 25, 6: 9, 5: 6, 4: 4, 3: 3, 2: 2}


def vp_pay(cards):
    r = C.rank(cards)
    if r == (8, 14):
        return 800
    if r[0] == 1:
        return 1 if r[1] >= 11 else 0
    return VP_PAYS.get(r[0], 0)


class VideoPoker(OwnHand):
    """9/6 Jacks or Better."""
    key, title = "video-poker", "Video Poker"

    def start(self, p, t, move):
        r = self.begin(p, t, self.single_bet(p, move))
        r["order"], r["phase"], r["hands"], r["decks"] = self.seats(t), "hold", {}, {}
        for sid in r["order"]:
            d = C.deck()
            r["hands"][sid], r["decks"][sid] = [d.pop() for _ in range(5)], d
            if sid != "you":
                r["risk"][sid] = self.stake(t, sid)

    def cards_text(self, cards):
        return "  ".join(f"[{i}] {C.show(c)}" for i, c in enumerate(cards, 1))

    def legal(self, p, t, sid):
        return "hold 1 3 5 (card positions to keep), hold all, or hold none"

    def act(self, p, t, sid, move):
        r, m = t["round"], re.sub(r"^(hold|keep)\s*", "", clean(move))
        if m in ("all", "everything"):
            keep = {1, 2, 3, 4, 5}
        elif m in ("none", "nothing", "draw"):
            keep = set()
        elif re.fullmatch(r"[1-5]([\s,&]+(and\s+)?[1-5])*", m):
            keep = {int(x) for x in re.findall(r"\d", m)}
        else:
            raise BadMove("Say which cards to keep: " + self.legal(p, t, sid))
        h = r["hands"][sid]
        r["hands"][sid] = [c if i in keep else r["decks"][sid].pop() for i, c in enumerate(h, 1)]
        r["moved"].append(sid)
        return f"You held {len(keep)} and now have {C.show(r['hands'][sid])}"

    def step(self, p, t):
        r = t["round"]
        for sid, h in r["hands"].items():
            r["ret"][sid] = r["risk"][sid] * vp_pay(h)
        r["done"] = True

    def public(self, p, t):
        r = t["round"]
        if not r["done"]:
            return f"Your hand: {(self.cards_text if 'you' not in r['moved'] else C.show)(r['hands']['you'])}"
        return "\n".join(f"{self.name(t, s)}: {C.show(h)}, {C.hand_name(h)}, pays {vp_pay(h)}x"
                         for s, h in r["hands"].items())

    def default(self, t, sid):
        return "hold none"


PAIR_PLUS = {1: 1, 2: 3, 3: 6, 4: 30, 5: 40}
ANTE_BONUS = {3: 1, 4: 4, 5: 5}


class ThreeCard(OwnHand):
    """Ante and Play, dealer qualifies with queen high, optional Pair Plus."""
    key, title = "three-card-poker", "Three Card Poker"
    bet_help = "ante AMOUNT, or ante AMOUNT pairplus AMOUNT"

    def start(self, p, t, move):
        m = re.sub(r"^(ante|bet)\s*", "", clean(move))
        x = re.fullmatch(r"(\S+?)(?:[\s,+]+(?:and\s+)?(?:(\S+)\s+)?pair ?plus(?:\s+(\S+))?)?", m)
        if not x or (x[2] and x[3]) or ("pair" in m and not (x[2] or x[3])):
            raise BadMove(self.bet_help)
        ante = amount(x[1], p["bankroll"] // 2)
        plus = amount(x[2] or x[3]) if x[2] or x[3] else 0
        r = self.begin(p, t, ante + plus)
        # Keep enough back to make the Play bet.
        spare = p["bankroll"] - 2 * ante - plus
        if spare < 0:
            t["round"] = None
            raise BadMove(f"You need {chips(2 * ante + plus)} chips: the ante, the matching play bet and any pair plus.")
        bots = self.bots(t)
        r["side"] = {b: min(v, spare // 2 // len(bots)) for b, v in r["side"].items()}
        d = C.deck()
        r.update(order=self.seats(t), phase="decide", ante={}, plus=plus, folded=[],
                 hands={s: [d.pop() for _ in range(3)] for s in self.seats(t)}, dealer=[d.pop() for _ in range(3)])
        for sid in r["order"]:
            r["ante"][sid] = ante if sid == "you" else self.stake(t, sid)
            if sid != "you":
                r["risk"][sid] = r["ante"][sid]

    def legal(self, p, t, sid):
        return f"play (bet another {chips(t['round']['ante'][sid])}) or fold"

    def act(self, p, t, sid, move):
        r, m = t["round"], clean(move)
        if m not in ("play", "fold"):
            raise BadMove("You can play or fold.")
        if m == "play":
            self.spend(p, t, sid, r["ante"][sid])
        else:
            r["folded"].append(sid)
        r["moved"].append(sid)
        return f"You {m}."

    def step(self, p, t):
        r = t["round"]
        d = C.rank3(r["dealer"])
        r["qualifies"] = d >= (0, 12)
        for sid, h in r["hands"].items():
            k, a = C.rank3(h), r["ante"][sid]
            if sid == "you" and r["plus"] and k[0] in PAIR_PLUS:
                r["ret"][sid] += r["plus"] * (1 + PAIR_PLUS[k[0]])
            if sid in r["folded"]:
                continue
            r["ret"][sid] += a * ANTE_BONUS.get(k[0], 0)
            if not r["qualifies"]:
                r["ret"][sid] += 3 * a
            elif k > d:
                r["ret"][sid] += 4 * a
            elif k == d:
                r["ret"][sid] += 2 * a
        r["done"] = True

    def public(self, p, t):
        r = t["round"]
        if not r["done"]:
            return f"Your hand: {C.show(r['hands']['you'])} ({C.HANDS3[C.rank3(r['hands']['you'])[0]]})\nDealer: three hidden cards"
        name = lambda h: C.HANDS3[C.rank3(h)[0]]
        lines = [f"Dealer: {C.show(r['dealer'])}, {name(r['dealer'])}" + ("" if r["qualifies"] else ", doesn't qualify")]
        return "\n".join(lines + [f"{self.name(t, s)}: {C.show(h)}, {name(h)}{', folded' if s in r['folded'] else ''}"
                                  for s, h in r["hands"].items()])

    def default(self, t, sid):
        return "fold"
