"""Copy the casino engine into every skill. Run after changing server/ or agents/:  python3 tools/bundle.py

The Claude app gives a skill only its own folder, so each one carries a copy."""
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LEAVE_OUT = {"hook.py"}
START = '''"""Run the casino from this skill's own folder. Copied here by tools/bundle.py."""
import sys
if sys.version_info < (3, 9):
    sys.exit("ClaudeCasino needs Python 3.9 or newer.")
sys.dont_write_bytecode = True
from casino import cli
cli.main()
'''


def files():
    """Every file a skill's scripts folder should hold."""
    out = {"play.py": START.encode()}
    src = ROOT / "server" / "casino"
    for f in sorted(src.rglob("*.py")):
        if f.name not in LEAVE_OUT:
            out[f"casino/{f.relative_to(src).as_posix()}"] = f.read_bytes()
    for f in sorted((ROOT / "agents").glob("*.md")):
        out[f"bots/{f.name}"] = f.read_bytes()
    return out


def skills():
    return sorted(f.parent for f in (ROOT / "skills").glob("*/SKILL.md"))


if __name__ == "__main__":
    for d in skills():
        shutil.rmtree(d / "scripts", ignore_errors=True)
        for name, data in files().items():
            f = d / "scripts" / name
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(data)
    print(f"Bundled into {len(skills())} skills.")
