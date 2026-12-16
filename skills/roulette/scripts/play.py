"""Run the casino from this skill's own folder. Copied here by tools/bundle.py."""
import sys
if sys.version_info < (3, 9):
    sys.exit("ClaudeCasino needs Python 3.9 or newer.")
sys.dont_write_bytecode = True
from casino import cli
cli.main()
