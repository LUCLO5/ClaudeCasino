"""Shared money handling for every game played against the house."""
import re
from ..util import BadMove, chips, clean, amount


class House:
    key = title = ""
    bet_help = "bet AMOUNT"
    multi = False          # True when one bot visit can hold several moves
    bots_bet = False       # True when bots choose where their stake goes

    # ---- helpers -----------------------------------------------------------
    def seats(self, t):
        return [s["id"] for s in t["seats"]]

    def bots(self, t):
        return [s["id"] for s in t["seats"] if s["id"] != "you"]

    def stake(self, t, sid):
        return next(s["stake"] for s in t["seats"] if s["id"] == sid)

    def name(self, t, sid):
        return next(s["name"] for s in t["seats"] if s["id"] == sid)

    def begin(self, p, t, total):
        """Open a round once the player's first bet is known."""
        if total < 1:
            raise BadMove("You need at least 1 chip on the table.")
        if total > p["bankroll"]:
            raise BadMove(f"You have {chips(p['bankroll'])} chips, so you can't bet {chips(total)}.")
        bots = self.bots(t)
        # Side pots use at most half of what's left, so one round can't wipe you
        # out and you keep chips for doubles, splits and odds.
        room = (p["bankroll"] - total) // 2 // len(bots) if bots else 0
        ids = self.seats(t)
        t["round"] = r = {
            "phase": "", "done": False, "log": [], "used": {},
            "risk": {i: 0 for i in ids}, "ret": {i: 0 for i in ids},
            "side": {b: min(self.stake(t, b), room) for b in bots}, "moved": []}
        r["risk"]["you"] = total
        return r

    def spend(self, p, t, sid, n):
        """Put more chips at risk mid-round."""
        r = t["round"]
        if sid == "you":
            free = p["bankroll"] - r["risk"]["you"] - sum(r["side"].values())
            if n > free:
                raise BadMove(f"That needs {chips(n)} more chips and you have {chips(free)} free.")
        r["risk"][sid] += n

    def single_bet(self, p, move):
        m = re.sub(r"^(bet|ante|deal|spin)\s*", "", clean(move))
        if not m:
            raise BadMove(f"Say how much: {self.bet_help}")
        return amount(m, p["bankroll"])

    # ---- the interface each game fills in ----------------------------------
    def start(self, p, t, move): raise NotImplementedError
    def pending(self, t): raise NotImplementedError
    def act(self, p, t, sid, move): raise NotImplementedError
    def step(self, p, t): raise NotImplementedError
    def public(self, p, t): raise NotImplementedError
    def view(self, p, t, sid): return self.public(p, t)
    def legal(self, p, t, sid): return self.bet_help
    def default(self, t, sid): raise NotImplementedError

    def waiting(self, t):
        r = t["round"]
        return [i for i in r["order"] if i not in r["moved"]]
