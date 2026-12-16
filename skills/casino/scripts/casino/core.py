"""The casino: tables, turns, tickets, side pots and the bankroll."""
import secrets
from . import cards as C
from . import store
from .util import BadMove, chips, signed
from .games.blackjack import Blackjack
from .games.craps import Craps
from .games.poker import Poker
from .games.simple import Baccarat, Roulette, Slots, ThreeCard, VideoPoker

GAMES = {g.key: g for g in (Blackjack(), Poker(), Roulette(), Craps(), Baccarat(), Slots(), VideoPoker(), ThreeCard())}
STAKES = {"beginner": 1000, "intermediate": 2500, "expert": 5000}
# Used only when Claude Code doesn't report what a bot wrote.
TYPICAL = {"beginner": 150, "intermediate": 300, "expert": 700}
NAMES = ["Mia", "Theo", "Priya", "Gus", "Lena", "Omar", "Ruby", "Felix", "Nadia", "Walt", "June", "Dex"]
QUIRKS = {
    "beginner": ["loves face cards", "hates folding or quitting", "chases losses", "bets on lucky number 7",
                 "gets nervous when the bet is big"],
    "intermediate": ["plays a bit too tight", "bluffs a little too often", "trusts the basic chart",
                     "gets bolder after a win"],
    "expert": ["patient and ruthless", "quietly aggressive", "loves thin value", "friendly talker, cold player"]}


def sit(p, game, bots=(), name="Player", buyin=None, big_blind=50):
    if game not in GAMES:
        raise BadMove(f"Pick a game: {', '.join(GAMES)}.")
    if p["table"]:
        if p["table"]["round"]:
            raise BadMove(f"You're in the middle of a {GAMES[p['table']['game']].title} round. Finish it, or leave first.")
        leave(p)
    if len(bots) > 5:
        raise BadMove("Five bots at most.")
    if game == "poker" and not bots:
        raise BadMove("Poker needs at least one bot to play against.")
    taken = {name.lower()}
    seats = [{"id": "you", "name": name, "net": 0}]
    pool = [n for n in C.rng.sample(NAMES, len(NAMES)) if n.lower() not in taken]
    for i, b in enumerate(bots, 1):
        level = str(b.get("level", "")).lower()
        if level not in STAKES:
            raise BadMove("Bot levels are beginner, intermediate and expert.")
        stake = int(b.get("bet") or STAKES[level])
        if not 1 <= stake <= 1_000_000:
            raise BadMove("A bot's bet must be between 1 and 1,000,000.")
        nm = str(b.get("name") or "").strip()[:20] or next(n for n in pool if n.lower() not in taken)
        if nm.lower() in taken:
            raise BadMove(f"Two players can't both be called {nm}.")
        taken.add(nm.lower())
        seats.append({"id": f"b{i}", "name": nm, "level": level, "stake": stake, "net": 0,
                      "quirk": C.rng.choice(QUIRKS[level])})
    t = {"game": game, "seats": seats, "round": None, "tickets": {}, "talk": [], "bank": 0}
    if game == "poker":
        if not 2 <= big_blind <= 100_000:
            raise BadMove("The big blind must be between 2 and 100,000.")
        t["bb"] = big_blind
        n = buyin if buyin else min(100 * big_blind, p["bankroll"])
        if not big_blind <= n <= p["bankroll"]:
            raise BadMove(f"Buy in for between {chips(big_blind)} and your bankroll of {chips(p['bankroll'])}.")
        p["bankroll"] -= n
        seats[0]["stack"] = n
        for s in seats[1:]:
            if s["stake"] < big_blind:
                raise BadMove(f"{s['name']}'s {chips(s['stake'])} chips don't cover the big blind.")
            s["stack"] = s["stake"]
    p["table"] = t
    lines = [f"Table open: {GAMES[game].title}. Bankroll {chips(p['bankroll'])}."]
    for s in seats[1:]:
        lines.append(f"- {s['name']}, {s['level']}, " + (f"{chips(s['stack'])} chips" if game == "poker"
                                                         else f"bets {chips(s['stake'])} a round"))
    if game == "poker":
        lines.append(f"- You, {chips(seats[0]['stack'])} chips. Blinds {big_blind // 2}/{big_blind}.")
    return "\n".join(lines + [f"To start: {GAMES[game].bet_help}"])


def table(p):
    if not p["table"]:
        raise BadMove("You aren't at a table. Sit down at one first.")
    return p["table"]


def play(p, move):
    t = table(p)
    g = GAMES[t["game"]]
    if not t["round"]:
        g.start(p, t, move)
        t["tickets"] = {}
    elif "you" not in g.pending(t):
        raise BadMove("It isn't your turn. " + waiting_text(p, t, g))
    else:
        g.act(p, t, "you", move)
    return advance(p, t, g)


def carry_on(p, skip=False):
    t = table(p)
    g = GAMES[t["game"]]
    if not t["round"]:
        return f"No round in progress. To start: {g.bet_help}"
    if skip:
        for sid in [s for s in g.pending(t) if s != "you"]:
            for _ in range(10):
                if sid not in g.pending(t):
                    break
                g.act(p, t, sid, g.default(t, sid))
            t["tickets"] = {k: v for k, v in t["tickets"].items() if v != sid}
    return advance(p, t, g)


def advance(p, t, g):
    r = t["round"]
    while not r["done"] and not g.pending(t):
        g.step(p, t)
    talk = ["Table talk:"] + [f"  {x}" for x in t["talk"]] if t["talk"] else []
    t["talk"] = []
    news = r["log"][r.get("told", 0):]
    r["told"] = len(r["log"])
    if r["done"]:
        pub = None if g.key == "poker" else g.public(p, t)
        result = settle(p, t, g)
        return "\n".join(["ROUND OVER", *news, *talk, pub or result[0], *result[1]])
    return "\n".join([*news, *talk, g.public(p, t), waiting_text(p, t, g)])


def waiting_text(p, t, g):
    pend = g.pending(t)
    if "you" in pend:
        return f"\nYOUR TURN: {g.legal(p, t, 'you')}"
    out = ["\nBOTS TO ACT:"]
    for sid in pend:
        ticket = next((k for k, v in t["tickets"].items() if v == sid), None)
        if not ticket:
            ticket = secrets.token_hex(4)
            t["tickets"][ticket] = sid
            t["round"]["used"][ticket] = sid
        s = next(s for s in t["seats"] if s["id"] == sid)
        out.append(f"- {s['name']}: agent casino:{s['level']}, ticket {ticket}")
    return "\n".join(out)


# ---- the bots' side of the table ----------------------------------------------
def seat_for(p, ticket):
    t = p["table"]
    sid = t and t["round"] and t["tickets"].get(str(ticket).strip())
    if not sid:
        raise BadMove("That ticket is finished. Stop here.")
    return t, GAMES[t["game"]], sid


def look(p, ticket):
    t, g, sid = seat_for(p, ticket)
    s = next(s for s in t["seats"] if s["id"] == sid)
    return (f"{g.title}. You are {s['name']}, who {'is ' if s['level'] == 'expert' else ''}{s['quirk']}.\n"
            + (f"Your bet this round: {chips(s['stake'])}. Your total so far: {signed(s['net'])}.\n" if g.key != "poker" else "")
            + g.view(p, t, sid) + f"\nYour moves: {g.legal(p, t, sid)}")


def act(p, ticket, move, say=""):
    t, g, sid = seat_for(p, ticket)
    out = g.act(p, t, sid, move)
    say = " ".join(str(say or "").split())[:140]
    if say:
        t["talk"].append(f"{g.name(t, sid)}: \"{say}\"")
    if g.multi and sid in g.pending(t):
        return f"{out}\nStill your turn: {g.legal(p, t, sid)}"
    del t["tickets"][str(ticket).strip()]
    return f"{out}\nYour turn is over. Stop here."


# ---- settling up ------------------------------------------------------------------
def burn_for(t, sid):
    """What a bot wrote this round: measured where possible, otherwise estimated."""
    tokens, guess = 0, False
    level = next(s["level"] for s in t["seats"] if s["id"] == sid)
    for ticket, who in t["round"]["used"].items():
        if who == sid:
            n = store.burned(ticket)
            guess |= n is None
            tokens += TYPICAL[level] if n is None else n
    return {"tokens": tokens, "guess": guess, "text": f"{chips(tokens)} tokens" + (" (estimated)" if guess else "")}


def settle(p, t, g):
    r = t["round"]
    burn = {s["id"]: burn_for(t, s["id"]) for s in t["seats"][1:]}
    st = p["stats"].setdefault(g.key, {"rounds": 0, "net": 0, "best": 0, "bots_burned": 0, "side": 0})
    if g.key == "poker":
        before = r["start"]["you"]
        lines, _ = g.settle(p, t, burn)
        r["done"] = True
        head = g.public(p, t)
        you = t["seats"][0]
        net, side = you["stack"] - before, 0
        for s in t["seats"][1:]:
            s["net"] += s["stack"] - r["start"][s["id"]]
        lines.append(f"You: {signed(net)} this hand. Stack {chips(you['stack'])}, bankroll {chips(p['bankroll'])}.")
        if you["stack"] < t["bb"]:
            lines.append("You're out of chips at this table. Say buyin AMOUNT, or leave.")
    else:
        head, lines, side = "", [""], 0
        net = r["ret"]["you"] - r["risk"]["you"]
        lines.append(f"You: {signed(net)} on your bet")
        for s in t["seats"][1:]:
            i, b, pot = s["id"], burn[s["id"]], r["side"][s["id"]]
            n = r["ret"][i] - r["risk"][i]
            s["net"] += n
            line = f"{s['name']} ({s['level']}): {signed(n)}, burned {b['text']}"
            if net > 0 > n:
                take = max(0, pot - b["tokens"])
                side += take
                line += f". Side pot: {chips(pot)} − {chips(min(pot, b['tokens']))} burned = {signed(take)} to you"
            elif net < 0 < n:
                side -= pot
                line += f". Side pot: {signed(-pot)} from you"
            elif pot:
                line += ". Side pot: no winner"
            lines.append(line)
        p["bankroll"] += net + side
        lines.append(f"Round total: {signed(net + side)}. Bankroll {chips(p['bankroll'])}.")
    st["rounds"] += 1
    st["net"] += net + side
    st["side"] += side
    st["best"] = max(st["best"], net + side)
    st["bots_burned"] += sum(b["tokens"] for b in burn.values())
    if worth(p) < 100:
        lines.append("You're bust. The house will stake you again for free: use rebuy.")
    store.sweep(list(r["used"]))
    t["round"], t["tickets"] = None, {}
    return head, lines


# ---- the cashier ---------------------------------------------------------------------
def worth(p):
    return p["bankroll"] + (p["table"]["seats"][0].get("stack", 0) if p["table"] else 0)


def leave(p):
    t = table(p)
    g, r, note = GAMES[t["game"]], t["round"], ""
    if r:
        if g.key == "poker":
            note = " You folded the hand in progress."
        else:
            lost = r["risk"]["you"] + sum(r["side"].values())
            p["bankroll"] -= lost
            st = p["stats"].setdefault(g.key, {"rounds": 0, "net": 0, "best": 0, "bots_burned": 0, "side": 0})
            st["rounds"] += 1
            st["net"] -= lost
            note = f" You walked out mid-round and gave up {chips(lost)}."
        store.sweep(list(r["used"]))
    p["bankroll"] += t["seats"][0].get("stack", 0)
    p["table"] = None
    return f"You left the {g.title} table.{note} Bankroll {chips(p['bankroll'])}."


def rebuy(p):
    if worth(p) >= 100:
        raise BadMove(f"You still have {chips(worth(p))} chips. Free rebuys are for when you're under 100.")
    if p["table"] and p["table"]["round"]:
        raise BadMove("Finish this round first.")
    p["bankroll"] += store.START
    p["rebuys"] += 1
    return f"The house stakes you {chips(store.START)} chips. Bankroll {chips(p['bankroll'])}. Rebuys so far: {p['rebuys']}."


def cashier(p):
    lines = [f"Bankroll: {chips(p['bankroll'])}"]
    if p["table"]:
        t = p["table"]
        lines.append(f"Seated at: {GAMES[t['game']].title}" + (", round in progress" if t["round"] else "")
                     + (f", {chips(t['seats'][0]['stack'])} chips on the table" if "stack" in t["seats"][0] else ""))
    lines.append(f"Free rebuys used: {p['rebuys']}")
    for k, s in p["stats"].items():
        lines.append(f"- {GAMES[k].title}: {s['rounds']} rounds, {signed(s['net'])} overall, best round {signed(s['best'])}, "
                     f"side pots {signed(s['side'])}, bots burned {chips(s['bots_burned'])} tokens")
    return "\n".join(lines + ["Games: " + ", ".join(GAMES)])


def show(p):
    t = table(p)
    g = GAMES[t["game"]]
    if not t["round"]:
        return f"{g.title}, between rounds. Bankroll {chips(p['bankroll'])}. To start: {g.bet_help}"
    return g.public(p, t) + "\n" + waiting_text(p, t, g)
