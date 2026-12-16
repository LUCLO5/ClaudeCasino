from .. import cards as C
from ..util import BadMove, chips, clean
from .house import House

V = {**{str(n): n for n in range(2, 10)}, "T": 10, "J": 10, "Q": 10, "K": 10, "A": 11}
TAG = {**{r: 1 for r in "23456"}, **{r: 0 for r in "789"}, **{r: -1 for r in "TJQKA"}}


def total(cards):
    """(best total, is it soft)"""
    n, aces = sum(V[c[0]] for c in cards), sum(c[0] == "A" for c in cards)
    while n > 21 and aces:
        n, aces = n - 10, aces - 1
    return n, aces > 0


class Blackjack(House):
    """Six decks, dealer stands on all 17s, blackjack pays 3:2, double any two
    cards, split up to four hands, double after split, split aces get one card."""
    key, title, multi = "blackjack", "Blackjack", True

    def draw(self, t):
        card = t["shoe"].pop()
        t["seen"].append(card)
        return card

    def start(self, p, t, move):
        r = self.begin(p, t, self.single_bet(p, move))
        if len(t.get("shoe", [])) < 78:
            t["shoe"], t["seen"] = C.deck(6), []
            r["log"].append("Fresh six-deck shoe.")
        r["hands"] = {}
        for sid in self.seats(t):
            if sid != "you":
                r["risk"][sid] = self.stake(t, sid)
            r["hands"][sid] = [{"cards": [self.draw(t), self.draw(t)], "bet": r["risk"][sid], "done": False}]
        up, hole = self.draw(t), t["shoe"].pop()   # the hole card stays out of the count
        r["dealer"] = [up, hole]
        for hs in r["hands"].values():
            if total(hs[0]["cards"])[0] == 21:
                hs[0]["done"] = hs[0]["natural"] = True
        r["phase"] = "dealer" if total(r["dealer"])[0] == 21 else "play"

    def active(self, r, sid):
        return next((h for h in r["hands"][sid] if not h["done"]), None)

    def pending(self, t):
        r = t["round"]
        if r["phase"] != "play":
            return []
        if self.active(r, "you"):
            return ["you"]
        return [b for b in self.bots(t) if self.active(r, b)]

    def options(self, p, t, sid):
        r = t["round"]
        h = self.active(r, sid)
        free = p["bankroll"] - r["risk"]["you"] - sum(r["side"].values()) if sid == "you" else 10**9
        out = ["hit", "stand"]
        if len(h["cards"]) == 2 and h["bet"] <= free:
            out.append("double")
            if V[h["cards"][0][0]] == V[h["cards"][1][0]] and len(r["hands"][sid]) < 4:
                out.append("split")
        return out

    def legal(self, p, t, sid):
        return ", ".join(self.options(p, t, sid))

    def act(self, p, t, sid, move):
        r, m = t["round"], clean(move)
        h = self.active(r, sid)
        m = {"h": "hit", "s": "stand", "stay": "stand", "d": "double", "double down": "double"}.get(m, m)
        opts = self.options(p, t, sid)
        if m not in opts:
            raise BadMove(f"You can: {', '.join(opts)}.")
        if m == "stand":
            h["done"] = True
        elif m == "hit":
            h["cards"].append(self.draw(t))
        elif m == "double":
            self.spend(p, t, sid, h["bet"])
            h["bet"] *= 2
            h["cards"].append(self.draw(t))
            h["done"] = True
        else:
            self.spend(p, t, sid, h["bet"])
            hs = r["hands"][sid]
            a, b = h["cards"]
            h["cards"] = [a, self.draw(t)]
            new = {"cards": [b, self.draw(t)], "bet": h["bet"], "done": False}
            hs.insert(hs.index(h) + 1, new)
            for x in (h, new):
                x["done"] = a[0] == "A" or total(x["cards"])[0] == 21
        if total(h["cards"])[0] >= 21:
            h["done"] = True
        if sid != "you":
            r["log"].append(f"{self.name(t, sid)}: {m}")
        return self.hands_text(r, sid)

    def step(self, p, t):
        r = t["round"]
        d = r["dealer"]
        t["seen"].append(d[1])
        live = any(not h.get("natural") and total(h["cards"])[0] <= 21 for hs in r["hands"].values() for h in hs)
        natural = total(d)[0] == 21
        while live and total(d)[0] < 17:
            d.append(self.draw(t))
        dt = total(d)[0]
        for sid, hs in r["hands"].items():
            for h in hs:
                n = total(h["cards"])[0]
                if h.get("natural"):
                    h["result"], back = ("push", h["bet"]) if natural else ("blackjack", h["bet"] + h["bet"] * 3 // 2)
                elif n > 21:
                    h["result"], back = "bust", 0
                elif natural or (dt <= 21 and dt > n):
                    h["result"], back = "lose", 0
                elif dt > 21 or n > dt:
                    h["result"], back = "win", h["bet"] * 2
                else:
                    h["result"], back = "push", h["bet"]
                r["ret"][sid] += back
        r["phase"], r["done"] = "over", True

    def hands_text(self, r, sid):
        out = []
        for h in r["hands"][sid]:
            n, soft = total(h["cards"])
            mark = h.get("result") or ("bust" if n > 21 else "done" if h["done"] else "playing")
            out.append(f"{C.show(h['cards'])} ({'soft ' if soft and n < 21 else ''}{n}) bet {chips(h['bet'])}, {mark}")
        return " | ".join(out)

    def public(self, p, t):
        r = t["round"]
        d = r["dealer"]
        lines = [f"Dealer: {C.show(d)} ({total(d)[0]})" if r["done"] else f"Dealer: {C.show(d[0])} + hidden card"]
        for sid in self.seats(t):
            lines.append(f"{self.name(t, sid)}: {self.hands_text(r, sid)}")
        return "\n".join(lines)

    def view(self, p, t, sid):
        level = next(s["level"] for s in t["seats"] if s["id"] == sid)
        out = self.public(p, t)
        if level == "expert":
            count = sum(TAG[c[0]] for c in t["seen"])
            decks = max(len(t["shoe"]) / 52, 0.5)
            out += f"\nHi-Lo running count {count:+d}, true count {count / decks:+.1f}."
        return out

    def default(self, t, sid):
        return "stand"
