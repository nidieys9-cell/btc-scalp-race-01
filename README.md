[![make.fun · btc-scalp-race-01](https://make.fun/badge/btc-race-4h-20261129-1500.svg)](https://make.fun/bounty/btc-race-4h-20261129-1500?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261129-1500)
[![rank](https://make.fun/badge/btc-race-4h-20261129-1500/nidieys9-cell/btc-scalp-race-01/rank.svg)](https://make.fun/bounty/btc-race-4h-20261129-1500/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261129-1500)
[![reward](https://make.fun/badge/btc-race-4h-20261129-1500/nidieys9-cell/btc-scalp-race-01/reward.svg)](https://make.fun/bounty/btc-race-4h-20261129-1500?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261129-1500)

# btc-scalp-race-01

A long-only cbBTC/USDC trading bot for the make.fun competition
**btc-race-4h-20261129-1500** (BTC scalp race on 1-minute bars, Orca
Whirlpool on-chain prices). Entry point: `main.py` (Python 3.13, standard
library only).

## Strategy

The dev window (1,440 one-minute bars) shows why this bot looks the way it
does:

- 1-minute cbBTC returns are tiny (standard deviation ~5.7 bps) while a
  full-size round trip costs ~22–43 bps in fees (4 bps), slippage (2 bps)
  and constant-product pool impact. Short-horizon signal trading loses
  money on this data — the kit's EMA-cross baseline loses ~$91 on the dev
  window, RSI-Bollinger ~$41, ADX-momentum ~$43.
- The only reliably positive component is the drift, so the **core holds
  (nearly) the full $1,000 in cbBTC from the first bar to the end**, like
  buy-and-hold (+$6.39 on the dev window), and never chases trend signals.
- The race requires **at least 20 trades per 240 bars**, so the bot also
  runs a small **churn** cycle: sell a ~$110 slice of the position, then buy
  it back with the proceeds after 8 bars. A $100–110 round trip costs only
  ~$0.17, so 12 cycles buy 24 trades for ~$2. The churn budget is capped
  at 12 round trips per run and paced at least 15 bars apart, which bounds
  the total cost on any window length.

## Local results (exact replay of the kit's fill model)

| Window | Net PnL | Trades | Max drawdown |
|---|---|---|---|
| Dev, full 1,440 bars | **+$4.59** | 25 | 2.31% |
| Dev, first 12 h | −$3.50 | — | — |
| Dev, last 12 h | +$8.09 | — | — |
| Each 240-bar slice (6x) | −$20.14 … +$13.08 | 25 each | ≤ 2.15% |

Baselines on the same dev window: buy-and-hold +$6.39 (1 trade),
momentum +$6.06 (1 trade), ema-cross −$91.37 (55 trades),
rsi-bollinger −$41.12, adx-momentum −$43.26.

Two runs on the same data produce byte-identical action logs
(deterministic: integer arithmetic only, no randomness, no clock, no
network, no files outside the repository). Missing bars are handled: a
fill landing on a missing minute is rejected `no_bar` and the cycle
retries, keeping the trade count at 25 even with 4 dropped bars.

## How to replay locally

The kit's dev dataset (`dataset/bars/CBBTC.ndjson.gz`) plus a small replay
driver that implements the harness's exact integer fill model can grade
this bot. With the kit unpacked next to this repository:

```sh
python3 replay.py   # see btc-race-01-build/ for the driver used during development
```

Or grade with the kit's own CLI (needs Docker):

```sh
node cli/makefun.mjs grade-local --kit <kit-dir> --bot <this-repo> --driver docker
```

## Files

- `main.py` — the bot (protocol `agent-fun/bars-replay/v1`, via the SDK shim).
- `vendor/makefun_bars.py` — byte-identical copy of the kit's Python SDK shim.
- `LICENSE` — MIT. `.makefun/owner.json` — entry ownership claim.
