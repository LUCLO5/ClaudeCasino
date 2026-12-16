"""A small MCP server over stdio, with no dependencies."""
import json
import sys
from . import core, store
from .util import BadMove

S, I, B = {"type": "string"}, {"type": "integer"}, {"type": "boolean"}

DEALING = """HOW TO DEAL
1. Show the table text in a code block, then one or two short lines as the dealer. Never change, add or guess a card or number.
2. On YOUR TURN, ask the player for their move and wait. If you have a tool for multiple-choice questions, offer the legal moves (or a few sensible bets) as choices. Never choose for them. Pass it to `play`.
3. On BOTS TO ACT, start one agent per line, using the agent type shown and the prompt "Ticket XXXXXXXX. Take your turn." and nothing else. Set run_in_background to false so you wait for them. If several are listed, start them all in the same message.
4. Then call `next`. It moves the game along and settles up. Repeat until ROUND OVER, then offer another round.
5. If a bot finishes without moving, call `next` with skip_waiting true and the house plays it safe for them.
`look` and `act` belong to the bots. Never call them, never read the casino's save files, and never hint at a hidden card."""


def obj(props=None, req=()):
    return {"type": "object", "properties": props or {}, "required": list(req), "additionalProperties": False}


TOOLS = {
    "sit": ("Open a casino table and choose who plays. Free play chips only.", obj({
        "game": {"type": "string", "enum": list(core.GAMES)},
        "bots": {"type": "array", "maxItems": 5, "items": obj({
            "level": {"type": "string", "enum": list(core.STAKES)},
            "bet": {**I, "description": "Chips this bot bets each round (its stack in poker). Defaults: 1000, 2500, 5000 by level."},
            "name": S}, ["level"])},
        "name": {**S, "description": "What to call the player"},
        "buyin": {**I, "description": "Poker only: chips to bring to the table"},
        "big_blind": {**I, "description": "Poker only, default 50"}}, ["game"]),
        lambda p, a: core.sit(p, a["game"], a.get("bots") or [], (a.get("name") or "Player").strip()[:20] or "Player",
                              a.get("buyin"), a.get("big_blind") or 50) + "\n\n" + DEALING),
    "play": ("Make the human player's move, in their words: a bet to start a round, or hit, fold, raise to 400, hold 1 3.",
             obj({"move": S}, ["move"]), lambda p, a: core.play(p, a["move"])),
    "next": ("Carry on after the bots have acted: the next turn, or the result.", obj({
        "skip_waiting": {**B, "description": "Play a safe default for any bot that failed to act"}}),
        lambda p, a: core.carry_on(p, bool(a.get("skip_waiting")))),
    "table": ("Show the current table again, for example after resuming a conversation.", obj(),
              lambda p, a: core.show(p) + "\n\n" + DEALING),
    "cashier": ("Show the bankroll, lifetime stats and list of games.", obj(), lambda p, a: core.cashier(p)),
    "rebuy": ("Free chips for a player who has gone bust.", obj(), lambda p, a: core.rebuy(p)),
    "leave": ("Leave the table and bank any chips on it. Mid-round, the player gives up their bets, so check first.",
              obj(), lambda p, a: core.leave(p)),
    "look": ("For casino bots only: see your own seat.", obj({"ticket": S}, ["ticket"]), lambda p, a: core.look(p, a["ticket"])),
    "act": ("For casino bots only: make your move.", obj({
        "ticket": S, "move": S, "say": {**S, "description": "Optional table talk, under 12 words"}}, ["ticket", "move"]),
        lambda p, a: core.act(p, a["ticket"], a["move"], a.get("say", "")))}


def call(name, args):
    if name not in TOOLS:
        return f"No such tool: {name}", True
    try:
        with store.profile() as p:
            return TOOLS[name][2](p, args), False
    except BadMove as e:
        return str(e), True
    except (KeyError, TypeError, ValueError, AttributeError) as e:
        return f"That call didn't make sense to the casino ({type(e).__name__}: {e}). Nothing changed.", True
    except (OSError, RuntimeError) as e:
        return f"The casino couldn't save: {e}", True


def handle(msg):
    m, params = msg.get("method"), msg.get("params") or {}
    if m == "initialize":
        return {"protocolVersion": params.get("protocolVersion", "2025-06-18"), "capabilities": {"tools": {}},
                "serverInfo": {"name": "casino", "version": "0.3.0"}}
    if m == "tools/list":
        return {"tools": [{"name": k, "description": d, "inputSchema": s} for k, (d, s, _) in TOOLS.items()]}
    if m == "tools/call":
        text, bad = call(params.get("name"), params.get("arguments") or {})
        return {"content": [{"type": "text", "text": text}], "isError": bad}
    if m == "ping":
        return {}
    return None


def main():
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    for line in sys.stdin:
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        if not isinstance(msg, dict) or "id" not in msg or "method" not in msg:
            continue
        res = handle(msg)
        out = {"jsonrpc": "2.0", "id": msg["id"]}
        out.update({"result": res} if res is not None else {"error": {"code": -32601, "message": "Unknown method"}})
        print(json.dumps(out, ensure_ascii=False), flush=True)
