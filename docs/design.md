# ClaudeCasino design

## Intent
Play casino games inside Claude against opponents that feel like different people. The hook is the burn: a bot bets tokens, thinking spends them, and beating it wins you what's left.

## Goals
- Eight main casino games, each started by one command.
- Up to five bots per table. Each is its own subagent at beginner, intermediate or expert level.
- Correct rules, real randomness and a bankroll that lasts between sessions.

Not goals: real money, online play, or refunding Claude usage (a plugin can't).

## Approaches considered
1. **Separate subagents with code running the table (chosen).** Hands stay private and each bot's tokens are counted separately. It's slower.
2. **One Claude playing everyone.** Faster, but it sees every hand and can't split the burn by bot.

## How it fits together
- `server/` is a small MCP server in plain Python. It holds the table and decides every card, roll and payout.
- `skills/` make the main Claude the dealer, who uses `sit`, `play`, `next`, `table`, `cashier`, `rebuy` and `leave`.
- `agents/` are the bots. Their only tools are `look` and `act`.
- Each bot turn gets a one-time ticket tied to one seat. A hook refuses `look` and `act` to anyone but a casino bot.
- When a bot stops, a second hook adds up the output tokens in its transcript and files them under its ticket. Rounds settle only when the dealer calls `next`, after every count is in.

- The Claude app skips a plugin's server, agents and hooks, and gives each skill only its own folder. So `tools/bundle.py` copies the engine into every skill, and `cli.py` runs it as a plain command. A test fails if the copies fall behind.

## Rules specific to this casino
- The player starts with 10,000 chips and gets a free 10,000 when under 100.
- House games: you win and the bot loses, you take its bet minus its burn. The reverse costs you the side pot.
- Side pots together use at most half of what's left after your own bet, so doubles and odds stay possible and one round can't wipe you out.
- Poker: burn comes out of each losing bot's contribution to a pot you win, and never exceeds it.
- Leaving mid-round gives up your bets, so a loss can't be dodged.
- Experts get computed odds, the blackjack count and notes on your past poker play. Beginners get none of it.
