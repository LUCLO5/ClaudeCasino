"""Saved state and the burn ledger, both plain files in the plugin's data folder."""
import contextlib
import json
import os
import re
import time
from pathlib import Path

START = 10_000


def home():
    d = os.environ.get("CASINO_DATA") or os.environ.get("CLAUDE_PLUGIN_DATA") or "~/.claude-casino"
    d = Path(d).expanduser()
    (d / "burn").mkdir(parents=True, exist_ok=True)
    return d


def fresh():
    return {"bankroll": START, "rebuys": 0, "stats": {}, "reads": {}, "table": None}


def _write(path, data):
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


@contextlib.contextmanager
def locked():
    """One change at a time, even with two Claude windows open."""
    lock = home() / "lock"
    for _ in range(200):
        try:
            os.close(os.open(lock, os.O_CREAT | os.O_EXCL))
            break
        except (FileExistsError, PermissionError):
            with contextlib.suppress(OSError):
                if time.time() - lock.stat().st_mtime > 20:   # left behind by a crash
                    lock.unlink()
            time.sleep(0.05)
    else:
        raise RuntimeError("The casino's save file is busy. Try again in a moment.")
    try:
        yield
    finally:
        with contextlib.suppress(OSError):
            lock.unlink()


@contextlib.contextmanager
def profile():
    """Load the profile, and save it only if nothing went wrong."""
    with locked():
        f = home() / "casino.json"
        p = json.loads(f.read_text(encoding="utf-8")) if f.exists() else fresh()
        yield p
        _write(f, p)


# ---- burn ledger: which agent holds which ticket, and what it spent ----------
def _safe(x):
    return re.sub(r"[^\w-]", "_", str(x))[:120]


def claim(agent, ticket):
    _write(home() / "burn" / f"agent-{_safe(agent)}.json", {"ticket": str(ticket)})


def record(agent, tokens):
    f = home() / "burn" / f"agent-{_safe(agent)}.json"
    if f.exists():
        t = json.loads(f.read_text(encoding="utf-8"))["ticket"]
        _write(home() / "burn" / f"ticket-{_safe(t)}.json", {"tokens": int(tokens)})


def burned(ticket):
    f = home() / "burn" / f"ticket-{_safe(ticket)}.json"
    return json.loads(f.read_text(encoding="utf-8"))["tokens"] if f.exists() else None


def sweep(tickets):
    names = {_safe(t) for t in tickets}
    for f in (home() / "burn").glob("*.json"):
        with contextlib.suppress(OSError, ValueError, KeyError):
            if f.name[7:-5] in names or (f.name.startswith("agent-") and json.loads(f.read_text())["ticket"] in tickets):
                f.unlink()
