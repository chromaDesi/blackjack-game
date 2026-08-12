# Blackjack

> **Status: In progress.** Core gameplay is complete and playable end to end
> (bet, deal, hit/stand/double/split, dealer AI, 3:2 payouts, bust-out) and
> the rules engine has a full test suite. It hasn't been packaged as a
> standalone executable yet and hasn't been tried on macOS/Linux — see
> [Roadmap](#roadmap) below.

You against the dealer, on a green felt table. Pure Python — the only
dependency is `tkinter`, which ships with the standard Windows/macOS Python
installer, so there is nothing to install.

## Play

```bash
python main.py
```

You start with **$500**. Set your bet with the chip buttons, press **DEAL**, and
play the hand. The game runs until you close the window or your balance reaches
$0.

## Controls

| Action | Button | Key |
| --- | --- | --- |
| Deal / next round | DEAL | `Space` or `Enter` |
| Hit | HIT | `H` |
| Stand | STAND | `S` |
| Double down | DOUBLE | `D` |
| Split | SPLIT | `P` |
| Raise / lower bet | +$5 … MAX | `↑` / `↓` |
| Quit | close the window | `Esc` |

Buttons grey out when a move is not legal — DOUBLE only lights up on your first
two cards and only if you can cover the extra bet, SPLIT only on a pair.

## House rules

- Blackjack pays **3:2** (a $100 natural returns $250; a $5 natural pays $7.50).
- Six-deck shoe, reshuffled once it drops below 25% penetration.
- Dealer stands on all 17s, soft 17 included.
- Double down on any first two cards, including after a split, then one card only.
- Split any equal-value pair up to **4 hands**. Split aces get exactly one card
  each and cannot be re-split or doubled. 21 on a split hand pays even money,
  not 3:2 — only a natural counts as blackjack.
- Dealer blackjack ends the round immediately; two blackjacks push.
- Table minimum is $5, but if you are down to less than that you can still push
  your last chips in.
- No insurance and no surrender.

## Files

| File | Purpose |
| --- | --- |
| `main.py` | Entry point. |
| `engine.py` | All the rules and money handling. No UI code, so it can be driven or tested on its own. |
| `ui.py` | The tkinter table: card drawing, dealing animation, buttons, keyboard. |
| `test_engine.py` | Rules tests — payouts, splits, soft totals, bankroll accounting. |

Run the tests with:

```bash
python test_engine.py
```

They cover the 3:2 payout, pushes, dealer blackjack, doubling, splitting
(including aces and the 4-hand cap), soft-17 dealer behaviour, bet limits, and
the game-over condition, plus a soak test that plays ~2,000 randomised rounds
and asserts the chips always balance and the bankroll never goes negative.

## Notes

- The window is drawn in a fixed design space and scaled to your monitor's DPI,
  so it stays sharp on a high-resolution display and shrinks to fit a small one.
- Cards deal one at a time out of the shoe in the top-right corner; the dealer
  draws with a pause between cards so you can follow the hand.
- At $0 the table closes with a summary. **NEW GAME** buys you back in for
  another $500 if you want to keep playing.

## Roadmap

Things not done yet:

- [ ] Verify/polish on macOS and Linux (built and tested on Windows so far).
- [ ] Package as a standalone executable (PyInstaller or similar) so it can
  run without a Python install.
- [ ] Sound effects for dealing, wins, and busts.
- [ ] Persist bankroll/session stats between launches.
- [ ] Optional insurance and surrender rules.
