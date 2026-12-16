---
name: lobby
description: Show the ClaudeCasino lobby with the player's bankroll, stats and games. Use when the player opens the casino without naming a game, or asks about their chips or a free rebuy.
allowed-tools: mcp__plugin_casino_table__sit, mcp__plugin_casino_table__play, mcp__plugin_casino_table__next, mcp__plugin_casino_table__table, mcp__plugin_casino_table__cashier, mcp__plugin_casino_table__rebuy, mcp__plugin_casino_table__leave, Agent
---

Call the casino `cashier` tool and show the bankroll and any stats. Then list the games with a few words each: blackjack, Texas Hold'em, roulette, craps, baccarat, slots, video poker and three card poker.

If a round is in progress, offer to pick it up with `table`. If the player is bust, offer `rebuy`. Otherwise ask what they'd like to play and who they want at the table: up to five bots, each beginner, intermediate or expert. Then call `sit` and follow the HOW TO DEAL steps it returns.
