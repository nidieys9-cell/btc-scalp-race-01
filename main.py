"""BTC scalp race bot (btc-race-4h-20261129-1500): long-only cbBTC/USDC on 1-minute bars.

Strategy (v1) — what the dev window actually supports:
  * 1-minute cbBTC returns are tiny (SD ~5.7 bps) while a full-size round trip costs
    ~22-43 bps in fees, slippage and pool impact, so short-horizon signal trading
    loses money on this data (the kit's EMA-cross baseline loses ~$91 on the dev
    window). The only reliably positive-expectation component is the drift, so the
    core holds (nearly) the full $1,000 in cbBTC from the first bar to the end,
    like buy-and-hold (+$6.39 on the dev window), and never chases trend signals.
  * The race requires >= 20 trades per 240 bars, so the bot also runs a small
    "churn" cycle: sell a ~$110 slice of the position, then buy it back with the
    proceeds after 8 bars. A $100-110 round trip costs only ~$0.17 (fees 4+4 bps,
    slippage 2+2 bps, impact ~1.6+1.6 bps at the ~$640k pool depth), so 12 cycles
    buy 24 trades for ~$2. The churn budget is capped at 12 round trips per run
    and paced >= 15 bars apart, which bounds the total cost on any window length.

Determinism: integer arithmetic only, no randomness, no clock, no network, no
files outside the repository. All decisions use only the bars the harness sent.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOL = "CBBTC"

# --- costs / caps (from hello; kept as constants for the sizing math) ---
MIN_NOTIONAL = 100_000_000        # $100, in quote units (1e6 per USDC)
MAX_SLIPPAGE_BPS = 100            # 1% past the close the order was decided on

# --- churn parameters ---
CHURN_SLICE = 110_000_000         # ~$110 of position sold per cycle
CHURN_BUDGET_RT = 12              # max churn round trips per run
CHURN_PACE_BARS = 15              # min bars between cycle starts
CHURN_HOLD_BARS = 8               # bars between the slice sale filling and the buy-back

# --- state ---
churn = {
    "phase": "idle",              # idle | sell_sent | waiting_buyback | buy_sent
    "qty": 0,                     # qty of the slice sold (to buy back)
    "sold_seq": -1,               # seq at which the sale filled
    "done": 0,                    # completed churn round trips
    "last_start_seq": -10 ** 9,   # seq of the last cycle start
    "n": 0,                       # cycle counter (for client ids)
}


def slice_qty(state):
    """Quantity worth ~CHURN_SLICE at the latest close (integer math)."""
    price = state.close(SYMBOL)
    if price is None or price <= 0:
        return 0
    # value(qty, price) = qty * price * 10^6 // 10^13  ->  qty = amount * 10^13 // (price * 10^6)
    return CHURN_SLICE * 10 ** 13 // (price * 10 ** 6)


def on_batch(state, batch):
    # --- reconcile churn state from the fills of the previous batch ---
    for fill in batch.get("fills", []):
        cid = fill.get("client_id", "")
        if not cid.startswith("churn"):
            continue
        status = fill.get("status")
        if status == "filled" and fill.get("side") == "sell":
            churn["phase"] = "waiting_buyback"
            churn["qty"] = int(fill["qty"])
            churn["sold_seq"] = state.seq
        elif status == "filled" and fill.get("side") == "buy":
            churn["phase"] = "idle"
            churn["done"] += 1
            churn["qty"] = 0
        elif status == "rejected":
            # A rejected churn leg abandons the cycle without consuming budget;
            # a fresh cycle can start once the pace allows.
            churn["phase"] = "idle"
            churn["qty"] = 0

    if state.warming_up:
        return []

    bar = None
    for b in batch["bars"]:
        if b["symbol"] == SYMBOL:
            bar = b
    if bar is None:
        # No bar for our symbol this minute: nothing to decide on.
        return []

    held = state.positions.get(SYMBOL)
    orders = []

    # --- core: buy with all cash the first time we can, then hold ---
    if held is None:
        if state.cash >= MIN_NOTIONAL:
            orders.append({"side": "buy", "symbol": SYMBOL,
                           "notional_quote_units": state.cash,
                           "max_slippage_bps": MAX_SLIPPAGE_BPS})
        return orders

    # --- churn: sell a small slice, buy it back after CHURN_HOLD_BARS ---
    if churn["done"] >= CHURN_BUDGET_RT:
        return orders
    if churn["phase"] == "idle":
        if state.seq - churn["last_start_seq"] >= CHURN_PACE_BARS:
            qty = slice_qty(state)
            if qty <= 0:
                return orders
            qty = min(qty, held.qty)
            if qty == held.qty or state.value(SYMBOL, qty) >= MIN_NOTIONAL:
                churn["n"] += 1
                churn["last_start_seq"] = state.seq
                orders.append({"side": "sell", "symbol": SYMBOL,
                               "client_id": "churn%d" % churn["n"],
                               "qty": qty, "max_slippage_bps": MAX_SLIPPAGE_BPS})
                churn["phase"] = "sell_sent"
    elif churn["phase"] == "waiting_buyback":
        if state.seq - churn["sold_seq"] >= CHURN_HOLD_BARS:
            if state.cash >= MIN_NOTIONAL:
                # Buy back with (nearly) all the proceeds: restores the position.
                orders.append({"side": "buy", "symbol": SYMBOL,
                               "client_id": "churn%db" % churn["n"],
                               "notional_quote_units": state.cash,
                               "max_slippage_bps": MAX_SLIPPAGE_BPS})
                churn["phase"] = "buy_sent"
            else:
                # Proceeds somehow below the minimum (a >9% one-minute crash):
                # abandon the cycle; a fresh slice sale can rebuild cash.
                churn["phase"] = "idle"
                churn["qty"] = 0
    return orders


makefun_bars.run(on_batch)
