"""Claude Code hooks: keep the dealer away from bots' cards, and count what each bot writes."""
import json
import sys
from pathlib import Path
from . import store

BOTS = {"casino:beginner", "casino:intermediate", "casino:expert"}


def count(path):
    """Output tokens in a transcript. One reply can span several lines that repeat its usage."""
    best = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        try:
            m = json.loads(line).get("message") or {}
            n = (m.get("usage") or {}).get("output_tokens")
        except (ValueError, AttributeError):
            continue
        if m.get("role") == "assistant" and isinstance(n, int):
            k = m.get("id") or line
            best[k] = max(best.get(k, 0), n)
    return sum(best.values())


def decide(allow, why):
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecisionReason": why,
                                   "permissionDecision": "allow" if allow else "deny"}}


def run(e):
    event, agent = e.get("hook_event_name"), e.get("agent_id")
    if event == "PreToolUse":
        if e.get("agent_type") not in BOTS or not agent:
            return decide(False, "Only the bots can use this. The dealer can't look at their cards.")
        store.claim(agent, (e.get("tool_input") or {}).get("ticket", ""))
        return decide(True, "Casino bot playing its own seat.")
    if event == "SubagentStop" and e.get("agent_type") in BOTS and e.get("agent_transcript_path"):
        n = count(e["agent_transcript_path"])
        if n:
            store.record(agent, n)
    return None


def main():
    try:
        out = run(json.load(sys.stdin))
    except Exception as x:   # never break the player's session over a missing count
        print(f"casino hook: {x}", file=sys.stderr)
        return
    if out:
        print(json.dumps(out))
