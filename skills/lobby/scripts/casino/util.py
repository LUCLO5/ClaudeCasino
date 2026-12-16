import re


class BadMove(Exception):
    """An illegal move. The message says what is legal."""


def chips(n):
    return f"{n:,}"


def signed(n):
    return f"+{n:,}" if n > 0 else f"−{-n:,}" if n < 0 else "0"


def clean(move):
    m = str(move).lower().strip().replace("’", "'")
    return re.sub(r"(?<=\d),(?=\d{3}(\D|$))", "", m)


_AMT = re.compile(r"(\d+(?:\.\d+)?)(k?)")


def amount(text, everything=0):
    """Read a chip count such as '500', '1.5k' or 'all'."""
    text = text.strip()
    if text in ("all", "all in", "all-in", "max"):
        return everything
    m = _AMT.fullmatch(text)
    if not m:
        raise BadMove(f"'{text}' isn't a chip amount. Try something like 500 or 1.5k.")
    n = float(m[1]) * (1000 if m[2] else 1)
    if n != int(n) or n < 1:
        raise BadMove("Bets must be whole chips, at least 1.")
    return int(n)


def parse_bets(move, everything=0):
    """'500 red, 100 17' -> [(500, 'red'), (100, '17')]"""
    out = []
    for part in re.split(r"[,;+]| and ", clean(move)):
        part = re.sub(r"^(bet|put|place(?= *\d))\s+", "", part.strip())
        if not part:
            continue
        bits = part.split(None, 1)
        if len(bits) != 2:
            raise BadMove(f"Write each bet as amount then target. I couldn't read '{part}'.")
        target = re.sub(r"^(on|the)\s+", "", re.sub(r"^(on|the)\s+", "", bits[1])).strip()
        out.append((amount(bits[0], everything), target))
    if not out:
        raise BadMove("Place at least one bet.")
    return out
