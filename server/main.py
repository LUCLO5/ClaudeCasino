import sys
if sys.version_info < (3, 9):
    sys.exit("Claude Casino needs Python 3.9 or newer.")
from casino import hook, mcp
(hook if "hook" in sys.argv[1:] else mcp).main()
