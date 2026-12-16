import re
from .. import cards as C
from ..util import BadMove, chips, clean, amount

STREETS = ["preflop", "flop", "turn", "river"]


class Poker:
    """No-limit Texas Hold'em cash game for two to six players."""
    key, title, multi, bots_bet = "poker", "Texas Hold'em", False, False
    bet_help = "deal"

    # ---- seats -------------------------------------------------------------
    def seat(self, t, sid):
        return next(s for s in t["seats"] if s["id"] == sid)

    def name(self, t, sid):
        return self.seat(t, sid)["name"]

    def live(self, t):
        return [s["id"] for s in t["seats"] if s["id"] not in t["round"]["folded"]]

    def after(self, t, sid):
        ids = [s["id"] for s in t["seats"]]
        i = ids.index(sid) + 1
        return ids[i:] + ids[:i]

    # ---- a hand ------------------------------------------------------------
    def start(self, p, t, move):
        m = clean(move)
        you, bb = self.seat(t, "you"), t["bb"]
        x = re.fullmatch(r"(?:buy ?in|top ?up|rebuy|add)\s+(.+)", m)
        if x:
            n = amount(x[1], p["bankroll"])
            if n > p["bankroll"]:
                raise BadMove(f"You have {chips(p['bankroll'])} chips away from the table.")
            p["bankroll"] -= n
            you["stack"] += n
        elif m not in ("deal", "start", "play", "next hand"):
            raise BadMove("Say deal to start the next hand, or buyin AMOUNT to add chips and deal.")
        if you["stack"] < bb:
            raise BadMove(f"You have {chips(you['stack'])} in front of you and the big blind is {bb}. "
                          "Say buyin AMOUNT to add chips.")
        for s in t["seats"]:
            if s["id"] != "you" and s["stack"] < bb:
                s["buyins"] = s.get("buyins", 0) + s["stake"]
                s["stack"] += s["stake"]
        ids = [s["id"] for s in t["seats"]]
        t["button"] = self.after(t, t["button"])[0] if t.get("button") in ids else C.rng.choice(ids)
        d = C.deck()
        t["round"] = r = {
            "phase": "preflop", "done": False, "log": [], "used": {}, "board": [], "deck": d, "folded": [],
            "hands": {i: [d.pop(), d.pop()] for i in ids}, "put": {i: 0 for i in ids}, "bet": {i: 0 for i in ids},
            "no_raise": [], "min_raise": bb, "to_act": [], "start": {s["id"]: s["stack"] for s in t["seats"]},
            "pay": {}, "seen": {"vpip": False, "pfr": False}}
        order = self.after(t, t["button"])
        sb, big = (t["button"], order[0]) if len(ids) == 2 else order[:2]
        self.put(t, sb, min(bb // 2, self.seat(t, sb)["stack"]))
        self.put(t, big, min(bb, self.seat(t, big)["stack"]))
        r["blinds"] = [sb, big]
        r["log"].append(f"{self.name(t, sb)} posts {bb // 2}, {self.name(t, big)} posts {bb}")
        r["price"] = bb
        r["to_act"] = [i for i in self.after(t, big) if self.seat(t, i)["stack"] > 0]
        self.tidy(t)

    def put(self, t, sid, n):
        s, r = self.seat(t, sid), t["round"]
        s["stack"] -= n
        r["bet"][sid] += n
        r["put"][sid] += n

    def pending(self, t):
        r = t["round"]
        return [] if r["done"] else r["to_act"][:1]

    def call_cost(self, t, sid):
        r = t["round"]
        return min(r["price"] - r["bet"][sid], self.seat(t, sid)["stack"])

    def limits(self, t, sid):
        """(smallest, largest) total bet this seat may raise to, or None."""
        r, stack = t["round"], self.seat(t, sid)["stack"]
        top = r["bet"][sid] + stack
        others = [i for i in self.live(t) if i != sid and self.seat(t, i)["stack"] > 0]
        if sid in r["no_raise"] or top <= r["price"] or not others:
            return None
        return min(r["price"] + r["min_raise"], top), top

    def legal(self, p, t, sid):
        cost, lim = self.call_cost(t, sid), self.limits(t, sid)
        out = ["check"] if cost == 0 else ["fold", f"call ({chips(cost)} more)"]
        if lim:
            verb = "raise to" if t["round"]["price"] else "bet"
            out.append(f"{verb} {chips(lim[0])}" + (f"-{chips(lim[1])}" if lim[1] > lim[0] else "") + ", all in")
        return ", ".join(out)

    def act(self, p, t, sid, move):
        r, m = t["round"], clean(move)
        if sid != r["to_act"][0]:
            raise BadMove("It isn't your turn.")
        cost, lim, price = self.call_cost(t, sid), self.limits(t, sid), r["price"]
        raised = None
        if m in ("all in", "all-in", "allin", "shove", "jam"):
            if lim:
                raised = lim[1]
            else:
                m = "call"
        x = re.fullmatch(r"(?:raise|bet)(?:\s+to)?\s+(\S+)", m)
        if x:
            if not lim:
                raise BadMove(f"You can't raise here. You can: {self.legal(p, t, sid)}.")
            raised = amount(x[1], lim[1])
            if not lim[0] <= raised <= lim[1]:
                raise BadMove(f"That must be a total between {chips(lim[0])} and {chips(lim[1])}.")
        if raised:
            full = raised - price >= r["min_raise"]
            others = [i for i in self.after(t, sid) if i != sid and i in self.live(t) and self.seat(t, i)["stack"] > 0]
            if full:
                r["min_raise"], r["no_raise"] = raised - price, []
            else:   # a short all-in doesn't reopen raising to anyone who already acted
                r["no_raise"] += [i for i in others if i not in r["to_act"]]
            self.put(t, sid, raised - r["bet"][sid])
            r["price"], r["to_act"] = raised, others
            word = f"{'raises to' if price else 'bets'} {chips(raised)}" + (" (all in)" if raised == lim[1] else "")
            kind = "raise"
        elif m in ("call", "check"):
            if m == "check" and cost:
                raise BadMove(f"You can't check, it's {chips(cost)} to call.")
            self.put(t, sid, cost)
            r["to_act"].pop(0)
            word, kind = (f"calls {chips(cost)}", "call") if cost else ("checks", "check")
        elif m in ("fold", "muck"):
            r["to_act"].pop(0)
            r["folded"].append(sid)
            word, kind = "folds", "fold"
        else:
            raise BadMove(f"You can: {self.legal(p, t, sid)}.")
        r["log"].append(f"{r['phase']}: {self.name(t, sid)} {word}")
        if sid == "you":
            self.study(p, r, kind, cost)
        self.tidy(t)
        return f"You {kind}."

    def tidy(self, t):
        """Drop anyone who no longer needs to act, and end the hand if one player is left."""
        r, live = t["round"], self.live(t)
        if len(live) == 1:
            r["to_act"], r["done"] = [], True
            return
        able = [i for i in live if self.seat(t, i)["stack"] > 0]
        r["to_act"] = [i for i in r["to_act"] if i in able and (len(able) > 1 or r["bet"][i] < r["price"])]

    def step(self, p, t):
        r = t["round"]
        i = STREETS.index(r["phase"])
        if i == 3:
            r["done"] = True
            return
        r["phase"] = STREETS[i + 1]
        r["board"] += [r["deck"].pop() for _ in range(3 if i == 0 else 1)]
        r["log"].append(f"{r['phase']}: {C.show(r['board'])}")
        r.update(bet={k: 0 for k in r["bet"]}, price=0, min_raise=t["bb"], no_raise=[])
        r["to_act"] = [i for i in self.after(t, t["button"]) if i in self.live(t)]
        self.tidy(t)

    # ---- reading the player -------------------------------------------------
    def study(self, p, r, kind, cost):
        q = p["reads"].setdefault("poker", {})

        def add(k):
            q[k] = q.get(k, 0) + 1
        if r["phase"] == "preflop":
            if kind in ("call", "raise") and not r["seen"]["vpip"]:
                r["seen"]["vpip"] = True
                add("vpip")
            if kind == "raise" and not r["seen"]["pfr"]:
                r["seen"]["pfr"] = True
                add("pfr")
        else:
            add({"raise": "aggressive", "call": "passive", "check": "checks", "fold": "folds"}[kind])
            if cost:
                add("faced")
                if kind == "fold":
                    add("gave_up")

    def reads(self, p, name):
        q = p["reads"].get("poker", {})
        n = q.get("hands", 0)
        if not n:
            return f"No history on {name} yet."
        pct = lambda a, b: f"{round(100 * a / b)}%" if b else "unknown"
        g = q.get
        out = (f"{name} over {n} hands: enters {pct(g('vpip', 0), n)} of pots, raises preflop {pct(g('pfr', 0), n)}, "
               f"folds to postflop bets {pct(g('gave_up', 0), g('faced', 0))}, "
               f"postflop bets/raises {g('aggressive', 0)} against {g('passive', 0)} calls.")
        if q.get("shown"):
            out += " Recent showdowns: " + "; ".join(q["shown"])
        return out

    # ---- display -------------------------------------------------------------
    def pot(self, r):
        return sum(r["put"].values())

    def public(self, p, t):
        r = t["round"]
        lines = [f"Board: {C.show(r['board']) or '(none yet)'}   Pot: {chips(self.pot(r))}"]
        for s in t["seats"]:
            i = s["id"]
            tags = [x for x, on in [("button", i == t["button"]), ("folded", i in r["folded"]),
                                    ("all in", s["stack"] == 0 and i not in r["folded"] and not r["done"])] if on]
            line = f"{s['name']}: {chips(s['stack'])}" + (f", bet {chips(r['bet'][i])}" if r["bet"][i] and not r["done"] else "")
            line += f" ({', '.join(tags)})" if tags else ""
            if i == "you":
                line += f"   {C.show(r['hands']['you'])}"
            elif i in r.get("shown", []):
                line += f"   {C.show(r['hands'][i])}"
            lines.append(line)
        return "\n".join(lines)

    def equity(self, t, sid, n=500):
        """Chance of winning against random hands, by dealing the hand out many times."""
        r = t["round"]
        mine, foes = r["hands"][sid], len(self.live(t)) - 1
        rest = [c for c in C.deck() if c not in mine and c not in r["board"]]
        need, score = 5 - len(r["board"]), 0.0
        import random
        for _ in range(n):
            x = random.sample(rest, need + 2 * foes)
            board = r["board"] + x[:need]
            me = C.rank(mine + board)
            best = [C.rank(x[need + 2 * k:need + 2 * k + 2] + board) for k in range(foes)]
            if me >= max(best):
                score += 1 / (1 + best.count(me))
        return score / n

    def view(self, p, t, sid):
        r, level = t["round"], self.seat(t, sid)["level"]
        lines = [f"Your cards: {C.show(r['hands'][sid])}", f"Board: {C.show(r['board']) or 'none yet (preflop)'}",
                 f"Pot: {chips(self.pot(r))}. Blinds {t['bb'] // 2}/{t['bb']}."]
        for s in t["seats"]:
            i = s["id"]
            who = "You" if i == sid else s["name"]
            lines.append(f"- {who}: {chips(s['stack'])} behind, {chips(r['bet'][i])} in this round"
                         + (", button" if i == t["button"] else "") + (", folded" if i in r["folded"] else ""))
        lines.append("This hand: " + "; ".join(r["log"]))
        if r["board"]:
            lines.append(f"You currently have {C.hand_name(r['hands'][sid] + r['board'])}.")
        cost = self.call_cost(t, sid)
        if level != "beginner" and cost:
            lines.append(f"Calling needs to win {100 * cost / (self.pot(r) + cost):.0f}% of the time to break even.")
        if level == "expert":
            lines.append(f"Equity against random hands: {100 * self.equity(t, sid):.0f}%.")
            lines.append(self.reads(p, self.name(t, "you")))
        elif level == "intermediate" and p["reads"].get("poker", {}).get("shown"):
            lines.append(f"{self.name(t, 'you')} last showed: {p['reads']['poker']['shown'][-1]}")
        return "\n".join(lines)

    def default(self, t, sid):
        return "fold" if self.call_cost(t, sid) else "check"

    # ---- paying out ------------------------------------------------------------
    def settle(self, p, t, burn):
        """Pay the pots. Returns (lines, chips the player earned from burn-adjusted pots)."""
        r, live, lines = t["round"], self.live(t), []
        put = dict(r["put"])
        # Return any bet nobody matched.
        top = sorted(put.values(), reverse=True)
        if top[0] > top[1]:
            who = max(put, key=put.get)
            self.seat(t, who)["stack"] += top[0] - top[1]
            put[who] -= top[0] - top[1]
        won = {}
        if len(live) == 1:
            won[live[0]] = sum(put.values())
            lines.append(f"{self.name(t, live[0])} wins {chips(sum(put.values()))}; everyone else folded.")
        else:
            r["shown"] = live
            rk = {i: C.rank(r["hands"][i] + r["board"]) for i in live}
            order = self.after(t, t["button"])
            floor = 0
            for level in sorted({put[i] for i in live}):
                pot = sum(min(v, level) - min(v, floor) for v in put.values())
                inn = [i for i in order if i in live and put[i] >= level]
                best = max(rk[i] for i in inn)
                win = [i for i in inn if rk[i] == best]
                for k, i in enumerate(win):
                    won[i] = won.get(i, 0) + pot // len(win) + (1 if k < pot % len(win) else 0)
                floor = level
            for i in live:
                lines.append(f"{self.name(t, i)} shows {C.show(r['hands'][i])}, {C.hand_name(r['hands'][i] + r['board'])}"
                             + (f", and wins {chips(won[i])}" if won.get(i) else ""))
        for i, n in won.items():
            self.seat(t, i)["stack"] += n
        # The burn: chips a losing bot spent thinking come out of what you won from it.
        pot, mine, taken = sum(put.values()), won.get("you", 0), 0
        if mine:
            for s in t["seats"]:
                i = s["id"]
                if i == "you" or won.get(i) or not put[i]:
                    continue
                cut = int(min(burn[i]["tokens"], put[i]) * mine / pot)
                taken += cut
                lines.append(f"{s['name']} lost {chips(put[i])} and burned {burn[i]['text']}: −{chips(cut)} from your winnings")
            self.seat(t, "you")["stack"] -= taken
        q = p["reads"].setdefault("poker", {})
        q["hands"] = q.get("hands", 0) + 1
        if "you" in r.get("shown", []):
            acts = ", ".join(x.replace(self.name(t, "you") + " ", "") for x in r["log"] if self.name(t, "you") + " " in x
                             and "posts" not in x)
            q["shown"] = (q.get("shown", []) + [f"{C.show(r['hands']['you'])} on {C.show(r['board'])} ({acts})"])[-3:]
        return lines, taken
