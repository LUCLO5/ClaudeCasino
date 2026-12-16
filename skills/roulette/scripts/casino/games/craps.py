import re
from .. import cards as C
from ..util import BadMove, chips, clean, parse_bets
from .house import House

PLACE = {4: (9, 5), 5: (7, 5), 6: (7, 6), 8: (7, 6), 9: (7, 5), 10: (9, 5)}
ODDS = {4: (2, 1), 5: (3, 2), 6: (6, 5), 8: (6, 5), 9: (3, 2), 10: (2, 1)}
HARD = {4: 7, 6: 9, 8: 9, 10: 7}


class Craps(House):
    """One round is one shooter: the come-out roll until the pass line is decided."""
    key, title, bots_bet = "craps", "Craps", True
    bet_help = ("Come-out: AMOUNT pass, dont pass, field, any seven, any craps. "
                "Once a point is set: AMOUNT odds (up to 3x your line bet), place 4/5/6/8/9/10, hard 4/6/8/10, "
                "field, any seven, any craps, or just roll")

    def read(self, move, limit, r):
        out = []
        point = r.get("point") if r else None
        for amt, x in parse_bets(move, limit):
            x = re.sub(r"\s*(line|bet)$", "", x.replace("'", "")).strip()
            x = {"dontpass": "dont pass", "do not pass": "dont pass", "any 7": "any seven", "seven": "any seven",
                 "craps": "any craps"}.get(x, x)
            m = re.fullmatch(r"(?:place|on)?\s*(4|5|6|8|9|10)", x)
            h = re.fullmatch(r"hard\s*(?:way\s*)?(4|6|8|10)", x)
            x = f"place {m[1]}" if m else f"hard {h[1]}" if h else x
            if x in ("pass", "dont pass"):
                if point:
                    raise BadMove("Line bets go down before the come-out roll.")
            elif x == "odds" or m or h:
                if not point:
                    raise BadMove(f"You can bet {x} once a point is set.")
            elif x not in ("field", "any seven", "any craps"):
                raise BadMove(f"'{x}' isn't a craps bet here. {self.bet_help}")
            out.append((amt, x))
        if sum(a for a, _ in out) > limit:
            raise BadMove(f"Those bets add up to more than your limit of {chips(limit)}.")
        return out

    def place(self, r, sid, bets):
        b = dict(r["bets"].setdefault(sid, {}))
        for amt, x in bets:
            if x == "odds":
                line = b.get("pass", 0) + b.get("dont pass", 0)
                if not line:
                    raise BadMove("Odds need a pass or don't pass bet behind them.")
                if b.get("pass") and b.get("dont pass"):
                    raise BadMove("Take odds with a bet on one side of the line, not both.")
                if b.get("odds", 0) + amt > 3 * line:
                    raise BadMove(f"Odds are capped at 3x your line bet, so {chips(3 * line)} in total.")
            b[x] = b.get(x, 0) + amt
        return b

    def start(self, p, t, move):
        bets = self.read(move, p["bankroll"], None)
        r = self.begin(p, t, sum(a for a, _ in bets))
        r.update(order=self.bots(t), phase="come-out", point=None, rolls=[], bets={})
        r["bets"]["you"] = self.place(r, "you", bets)

    def pending(self, t):
        r = t["round"]
        if r["done"]:
            return []
        w = self.waiting(t)
        return ["you"] if "you" in w else w

    def legal(self, p, t, sid):
        r = t["round"]
        if sid == "you":
            return self.bet_help
        if r["phase"] == "come-out":
            return f"up to {chips(self.stake(t, sid))} on pass, dont pass, field, any seven or any craps, such as '500 pass'"
        return f"roll (add nothing), or up to {chips(2 * self.stake(t, sid))} more, such as '500 odds' or '300 place 6'"

    def act(self, p, t, sid, move):
        r, m = t["round"], clean(move)
        if m not in ("roll", "shoot", "pass on bets", "none"):
            if sid == "you":
                limit = p["bankroll"]
            else:
                limit = self.stake(t, sid) * (1 if r["phase"] == "come-out" else 2)
            bets = self.read(m, limit, r)
            new = self.place(r, sid, bets)
            self.spend(p, t, sid, sum(a for a, _ in bets))
            r["bets"][sid] = new
        elif r["phase"] == "come-out":
            raise BadMove("Put at least one bet down before the come-out roll.")
        r["moved"].append(sid)
        return "Your bets: " + self.bets_text(r["bets"].get(sid, {}))

    def bets_text(self, b):
        return ", ".join(f"{chips(a)} {x}" for x, a in b.items()) or "none"

    def step(self, p, t):
        r = t["round"]
        a, b = C.rng.randint(1, 6), C.rng.randint(1, 6)
        n, point, over = a + b, r["point"], False
        r["rolls"].append((a, b))
        won = None
        if point is None:
            if n in (7, 11, 2, 3, 12):
                over, won = True, n in (7, 11)
            else:
                r["point"] = n
        elif n == point or n == 7:
            over, won = True, n == point
        for sid, bets in r["bets"].items():
            for x in sorted(bets, key=lambda k: k != "odds"):   # odds need the line bet intact
                amt, back, gone = bets[x], 0, False
                if x == "field":
                    back = amt * (3 if n in (2, 12) else 2 if n in (3, 4, 9, 10, 11) else 0)
                    gone = True
                elif x == "any seven":
                    back, gone = amt * 5 if n == 7 else 0, True
                elif x == "any craps":
                    back, gone = amt * 8 if n in (2, 3, 12) else 0, True
                elif x.startswith("place"):
                    num = int(x.split()[1])
                    if n == num:
                        u, v = PLACE[num]
                        r["ret"][sid] += amt * u // v   # the winnings; the bet stays up
                    if n == 7:
                        gone = True
                    elif over:
                        back, gone = amt, True
                elif x.startswith("hard"):
                    num = int(x.split()[1])
                    if n == num and a == b:
                        back, gone = amt * (HARD[num] + 1), True
                    elif n in (7, num):
                        gone = True
                    elif over:
                        back, gone = amt, True
                elif over and x == "pass":
                    back, gone = 2 * amt if won else 0, True
                elif over and x == "dont pass":
                    back, gone = (amt if point is None and n == 12 else 0 if won else 2 * amt), True
                elif over and x == "odds":
                    u, v = ODDS[point]
                    if bets.get("pass"):
                        back = amt + amt * u // v if won else 0
                    else:
                        back = amt + amt * v // u if not won else 0
                    gone = True
                r["ret"][sid] += back
                if gone:
                    bets[x] = 0
            r["bets"][sid] = {x: v for x, v in bets.items() if v}
        if over:
            r["done"], r["won"] = True, won
        else:
            r["order"] = (["you"] + self.bots(t)) if r["phase"] == "come-out" else ["you"]
            r["phase"], r["moved"] = "point", []

    def public(self, p, t):
        r = t["round"]
        lines = []
        if r["rolls"]:
            lines.append("Rolls: " + ", ".join(f"{a}+{b}={a + b}" for a, b in r["rolls"]))
        if r["done"]:
            n = sum(r["rolls"][-1])
            lines.append(("Pass line wins" if r["won"] else "Seven out" if n == 7 else "Craps") + f" on {n}.")
        else:
            lines.append(f"Point: {r['point']}" if r["point"] else "Come-out roll next")
            for s, b in r["bets"].items():
                lines.append(f"{self.name(t, s)}: {self.bets_text(b)}")
        return "\n".join(lines)

    def default(self, t, sid):
        return f"{self.stake(t, sid)} pass" if t["round"]["phase"] == "come-out" else "roll"
