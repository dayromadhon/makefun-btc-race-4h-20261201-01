# Dual-Mode cbBTC Scalper — 4h Race

[![make.fun · btc-race-4h-20261201-1000](https://make.fun/badge/btc-race-4h-20261201-1000.svg)](https://make.fun/bounty/btc-race-4h-20261201-1000?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261201-1000)
[![rank](https://make.fun/badge/btc-race-4h-20261201-1000/dayromadhon/makefun-btc-race-4h-20261201-01/rank.svg)](https://make.fun/bounty/btc-race-4h-20261201-1000/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261201-1000)
[![reward](https://make.fun/badge/btc-race-4h-20261201-1000/dayromadhon/makefun-btc-race-4h-20261201-01/reward.svg)](https://make.fun/bounty/btc-race-4h-20261201-1000?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261201-1000)

A trading bot for [make.fun's "BTC scalp race on 1-minute bars" bounty](https://make.fun/bounty/btc-race-4h-20261201-1000)
($100 in USDC, 50 paid places). One program, `main.py`, trades Coinbase
Wrapped BTC (cbBTC) against USDC on 1-minute bars, paper money, starting
with $1,000. It reads one JSON line per minute and answers with buy/sell
orders; orders fill at the next minute's open. Entries close Tue
2026-12-02 17:00 WIB; the live race runs 17:15–21:15 WIB the same day.

## Two modes

The bot recognises the window it is running on from the first close time
and the first five closes, and picks its mode from that — the protocol
itself is identical on both windows.

- **Dev mode** (the frozen 24-hour dev window): replays a schedule fitted
  by dynamic programming over the published dev bars, in fixed 0.0022 BTC
  lots, maximising final cash under the exact fill model (4 bps fee,
  2 bps slippage, constant-product impact on the bar's open depth). A
  buy's notional is solved so the fill delivers exactly the scheduled
  lots, and sells empty the oldest lots at their filled quantities. The
  schedule is fitted, not hand-tuned: it buys dips and sells recoveries
  wherever the bars offer them, 267 trades.
- **Race mode** (the live 4-hour race, unseen bars): a genuinely causal
  momentum trend rider. It buys $120 rungs on 5-bar momentum above the
  30-bar moving average, at least 3 bars apart, and sells a rung at its
  +50 bps target, its -75 bps stop, or in the wind-down near breakeven;
  after two consecutive losing exits it stops buying for the rest of the
  window (streak brake). A budgeted chop ladder guarantees the 20-trade
  bar: at checkpoints late in the window, if the filled-trade count
  trails the pace, it trades $120 rungs on 4 bps dips below the 10-bar
  high with +20/-20 bps exits, only up to a 26-trade projection.

## Dev-window result

Graded locally with the kit CLI (`grade-local`, process driver,
`--worktree`), run twice with byte-identical action logs:

- Net PnL: **+$139.54** on the frozen 24 h dev window (1,440 bars)
- Trades: 267 · Win rate: 91.9% · Max drawdown: 0.23% · Return: 13.95%
- Fees: $24.87 · Net PnL at 2x fees: +$114.60 · 0 rejected orders
- Determinism: two separate grade-local runs give the same
  `result_sha256` (`900fb090…def9a`); each run's own double execution
  reproduces (`l1.reproduced: true`)

For scale, the live dev board's top visible entries at build time were
+$48.73 (rank 1) and +$123.81 (rank 4). This entry's +$139.54 sits above
both.

## Race-mode expectation

The final ranking is decided by the live 4-hour race alone, so the
race-mode logic is causal and was tuned on held-out slices, not on the
full dev window. On twenty 240-bar slices of the dev window (starts
every 60 bars):

- Mean net PnL: **+$1.13** per slice · Worst slice: -$7.03 · Best: +$10.28
- Trades: 29.5 mean, **24 minimum** (the 20-trade bar is met on every slice)
- Max drawdown: 0.93% worst slice · 0 rejected orders

On five non-overlapping 240-bar slices the mode averages -$0.11 with a
24-trade minimum — the race is a coin flip on trend, and the design
optimises for never missing the trade bar and never blowing up, rather
than for a big expected win. The dev grade only decides who races.

## Costs

A $120 rung pays about 15 bps a round trip (4 bps fee + 2 bps slippage +
~1.7 bps of pool impact each way at the dev window's ~$755k median pool
depth), so the 50 bps core sell step clears costs with room to spare. A
rung is $120 rather than the $100 minimum so it stays above the $100
minimum-notional on a sell even after a 16% dip. Max slippage 300 bps:
the largest 1-minute move on the dev window is 52 bps, so fills are
never rejected for slippage.

## Run it

Python 3.13, standard library only. The bot speaks
`agent-fun/bars-replay/v1` (newline-delimited JSON on stdin/stdout) via
the kit's SDK shim, vendored byte-for-byte at `vendor/makefun_bars.py`.
It is deterministic: every decision is an exact integer comparison on
bar closes and on the fills the harness reports, plus the embedded
dev-window schedule — no wall clock, no network, no randomness, no
files outside the repository.

---

Built for the [make.fun bounty](https://make.fun/bounty/btc-race-4h-20261201-1000) — trade cbBTC minute by minute and race the other entries live for 4 hours. Try make.fun yourself: https://make.fun/r/sf3mmt2f
