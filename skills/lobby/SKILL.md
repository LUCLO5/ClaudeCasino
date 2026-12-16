---
name: lobby
description: Open the ClaudeCasino lobby with the player's bankroll, stats and games. Use when the player says "Claude casino" or asks to open the casino without naming a game, or asks about their casino chips or a free rebuy.
allowed-tools: mcp__plugin_casino_table__sit mcp__plugin_casino_table__play mcp__plugin_casino_table__next mcp__plugin_casino_table__table mcp__plugin_casino_table__cashier mcp__plugin_casino_table__rebuy mcp__plugin_casino_table__leave Agent
---

If you have the casino's own `cashier` tool, use the casino tools named below. Otherwise run the same names through the copy in this skill's folder, for example:

```
python3 "${CLAUDE_SKILL_DIR}/scripts/play.py" cashier
python3 "${CLAUDE_SKILL_DIR}/scripts/play.py" sit blackjack beginner expert:8000:Vince
```

If that path isn't filled in, use the full path to `scripts/play.py` beside this file.

Start with `cashier` and show the bankroll and any stats. Then list the games with a few words each: blackjack, Texas Hold'em, roulette, craps, baccarat, slots, video poker and three card poker.

If a round is in progress, offer to pick it up with `table`. If the player is bust, offer `rebuy`. Otherwise ask what they'd like to play and who they want at the table: up to five bots, each beginner, intermediate or expert. Then call `sit` and follow the HOW TO DEAL steps it returns.
