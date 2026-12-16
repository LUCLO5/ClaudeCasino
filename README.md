# ClaudeCasino

A free-to-play casino that runs inside Claude. Pick a game, fill the table with Claude subagents at the skill level you want, and run up a bankroll.

Chips have no cash value. There's nothing to buy, win or cash out.

## Install

### Claude app

1. Go to [Customize > Plugins](https://claude.ai/customize/plugins), choose **Add marketplace** and enter `LUCLO5/ClaudeCasino`.
2. Add the **casino** plugin.
3. Start a new chat and type `/casino`.

Code execution has to be on, because a script deals the cards.

### Claude Code

You need [Claude Code](https://code.claude.com) and Python 3.9 or newer, available as `python3`. There are no other dependencies.

```
/plugin marketplace add LUCLO5/ClaudeCasino
/plugin install casino@casino-floor
```

Restart Claude Code, then open the menu, or go straight to a table:

```
/casino
/casino:blackjack 2 beginners and an expert
```

## Games

| Command | Game |
|---|---|
| `/casino` | A menu: pick the game, the bots, their skill and their bets. Also your bankroll and free rebuys |
| `/casino:blackjack` | Six decks, dealer stands on 17, blackjack pays 3:2 |
| `/casino:poker` | No-limit Texas Hold'em cash game |
| `/casino:roulette` | European wheel with a single zero |
| `/casino:craps` | Pass, don't pass, odds, place bets, hardways |
| `/casino:baccarat` | Player, banker or tie |
| `/casino:slots` | Three machines, each returning about 95% |
| `/casino:video-poker` | 9/6 Jacks or Better |
| `/casino:three-card-poker` | Ante and play, with optional pair plus |

## Claude app or Claude Code?

Every game works in both. The app ignores a plugin's server, agents and hooks, so there each skill runs its own copy of the casino.

| | Claude app | Claude Code |
|---|---|---|
| Bots | Subagents if the chat has them, otherwise Claude plays each seat in turn | Always separate subagents |
| Tokens burned | Estimated | Measured |
| Bots' cards | Claude is told not to peek | A hook blocks peeking |
| Bankroll | May reset in a new chat | Saved between sessions |

## The bots

Seat up to five. In Claude Code, each one is a separate Claude subagent that sees only its own seat.

| Level | Model | Default bet | How it plays |
|---|---|---|---|
| Beginner | Haiku | 1,000 | On gut feeling |
| Intermediate | Sonnet | 2,500 | Solid basics and the odd bluff |
| Expert | Opus | 5,000 | Uses odds and card counts, and adapts to how you play poker |

You can set your own bets and names: `/casino:roulette an expert called Vince betting 8000`.

## Winning a bot's tokens

Every bot puts up its bet, and thinking costs it. If you win and the bot loses, you collect its bet minus the tokens it really burned:

```
Expert's bet          5,000
Tokens it burned       −140
You collect          +4,860
```

- If you lose and the bot wins, you pay it the side pot.
- If you both win, both lose or either of you breaks even, the side pot stays put.
- Burn counts only what the bot writes, including its thinking. It can't take your winnings from a bot below zero.
- Side pots shrink when your bankroll can't cover them.
- In poker, the bot's bet is its stack. When you win a pot, each losing bot's burn comes out of what it put in.

If a bot's token count isn't available, the casino uses a typical figure and marks it "(estimated)".

**These are play tokens.** Bots use your real Claude usage to play, and winning doesn't give any of it back. Experts cost the most, and poker uses the most turns.

## Fair play

Code shuffles, deals, rolls and pays, so Claude can't make up a card. In Claude Code, the dealer never receives a bot's hidden cards, and a hook blocks it from asking for them. In the app that's an instruction, not a block. The save file does sit on your own computer, so a determined cheat could open it.

In Claude Code, your bankroll is saved between sessions. Uninstalling the plugin deletes it unless you keep the plugin's data.

## Development

```
python3 tools/bundle.py                     # after changing server/ or agents/
python3 -m unittest tests/test_casino.py
claude --plugin-dir .
```

The rules and reasoning are in [docs/design.md](docs/design.md).

ClaudeCasino is an independent project. It isn't made or endorsed by Anthropic. MIT licensed.
