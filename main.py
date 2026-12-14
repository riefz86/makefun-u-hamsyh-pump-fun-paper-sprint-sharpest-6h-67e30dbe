"""Velocity scalp paper bot (agent-fun/replay/v2).

Idea: in a 6-hour sprint the edge is entering while a fresh coin is still
accelerating, not after it has already proven itself twice.  A coin
qualifies when, within 450 slots of creation, its real reserves reach
4 SOL on the back of broad, buy-dominated flow: at least five distinct
buyers in the last 240 slots, buy volume at least 1.6x sell volume, no
single buyer supplying more than 60% of that buy volume, and a creator
opening buy between 0.1 and 2.5 SOL (some skin in the game, not a bundle
preparing to dump).  The stake is the harness cap (1% of real reserves)
up to 0.30 SOL, at most five positions, each coin bought once so round
trips spread over distinct mints toward the 20-coin bar.  Exits are
tight, matching a scalp: +18% take profit, a trailing stop armed at
+10% and firing 5% below the peak mark, -9% hard stop, 500-slot limit.
If qualifying coins arrive too slowly to clear 20 round trips, the
reserve and flow bars step down twice late in the window.  An equity
floor stops new buys after a deep drawdown.  Past events only, fully
deterministic: candidates are scored and sorted by (-score, mint).
"""

import os
import sys
from collections import deque

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bot  # noqa: E402

SOL = makefun_bot.LAMPORTS_PER_SOL
MAX_STAKE = 300_000_000
MIN_STAKE = 12_000_000
HOLD_LIMIT = 500
TAKE_PROFIT = 1.18
TRAIL_ARM = 1.10
TRAIL_DROP = 0.95
STOP_LOSS = 0.91
EQUITY_FLOOR = 9_300_000_000
FLOW_WINDOW = 240

seen = {}    # mint -> {"created", "dev_buy", "flow" deque, "last"}
held = {}    # mint -> [first held slot, peak mark/cost ratio]
bought = set()
first_slot = None


def price(curve):
    if curve is None or not curve.virtual_token_reserves:
        return 0.0
    return curve.virtual_quote_reserves / curve.virtual_token_reserves


def ingest(batch):
    touched = []
    for e in batch["events"]:
        mint = e["mint"]
        c = seen.get(mint)
        if c is None:
            c = seen[mint] = {"created": None, "dev_buy": None,
                              "flow": deque(), "last": batch["slot"]}
        c["last"] = batch["slot"]
        if e["event"] == "CreateEvent":
            c["created"] = e["slot"]
        elif e["event"] == "TradeEvent":
            amount = int(e.get("quote_amount") or e.get("sol_amount") or 0)
            if c["dev_buy"] is None:
                c["dev_buy"] = amount
            c["flow"].append((e["slot"], bool(e["is_buy"]), amount, e.get("user")))
            if mint not in touched:
                touched.append(mint)
        while c["flow"] and c["flow"][0][0] < batch["slot"] - FLOW_WINDOW:
            c["flow"].popleft()
    return touched


def qualifies(state, mint, relax):
    """Velocity score for a fresh accelerating coin, else None."""
    curve = state.curves.get(mint)
    c = seen.get(mint)
    if curve is None or c is None or curve.complete or mint in bought:
        return None
    if c["created"] is None or c["dev_buy"] is None:
        return None
    age = state.slot - c["created"]
    min_real, max_age, min_buyers, flow_ratio = (
        (4 * SOL, 450, 5, 1.6),
        (3 * SOL, 600, 4, 1.4),
        (2 * SOL, 900, 3, 1.2),
    )[relax]
    if age > max_age or curve.real_quote_reserves < min_real:
        return None
    if not (100_000_000 <= c["dev_buy"] <= 2_500_000_000):
        return None
    buy = sell = 0
    buyers = {}
    for _, is_buy, amount, user in c["flow"]:
        if is_buy:
            buy += amount
            buyers[user] = buyers.get(user, 0) + amount
        else:
            sell += amount
    if buy < flow_ratio * max(sell, 1) or len(buyers) < min_buyers:
        return None
    if buyers and max(buyers.values()) > 0.60 * buy:
        return None
    # Reserves reached per slot of age: pure acceleration, plus breadth.
    return curve.real_quote_reserves / (age + 40) / SOL + 0.015 * min(len(buyers), 20)


def should_exit(state, mint, holding):
    info = held.setdefault(mint, [state.slot, 1.0])
    p = price(state.curves.get(mint))
    if p <= 0 or holding.cost_lamports <= 0:
        return False
    ratio = holding.token_amount * p / holding.cost_lamports
    info[1] = max(info[1], ratio)
    curve = state.curves.get(mint)
    # Liquidity vanishing under us: leave while the book can still pay.
    if curve is not None and curve.real_quote_reserves < 1_200_000_000 \
            and ratio < 1.05 and state.slot - info[0] > 60:
        return True
    return (ratio >= TAKE_PROFIT or ratio <= STOP_LOSS
            or (info[1] >= TRAIL_ARM and ratio <= info[1] * TRAIL_DROP)
            or state.slot - info[0] > HOLD_LIMIT)


def on_batch(state, batch):
    global first_slot
    if first_slot is None:
        first_slot = batch["slot"]
    touched = ingest(batch)
    caps = state.hello["caps"]
    pending = {p.order["mint"] for p in state.pending.values()}
    orders = []
    for mint in sorted(state.positions):
        if mint not in pending and should_exit(state, mint, state.positions[mint]):
            orders.append({"side": "sell", "mint": mint,
                           "token_amount": state.positions[mint].token_amount,
                           "max_slippage_bps": 2500})
            pending.add(mint)
    for mint in list(held):
        if mint not in state.positions and mint not in pending:
            del held[mint]

    equity = state.cash + sum(
        int(h.token_amount * price(state.curves.get(m)))
        for m, h in state.positions.items())
    slots_free = caps["max_open_positions"] - state.committed_position_count()
    if slots_free <= 0 or equity < EQUITY_FLOOR:
        return orders[: caps["max_orders_per_batch"]]
    elapsed = state.slot - first_slot
    relax = 2 if elapsed > 30000 and len(bought) < 14 else \
        1 if elapsed > 16000 and len(bought) < 7 else 0
    scored = sorted((-s, m) for m in touched
                    if m not in pending and m not in state.positions
                    for s in [qualifies(state, m, relax)] if s is not None)
    free = state.free_cash_lamports()
    tx = state.tx_fee_lamports()
    for _, mint in scored:
        if slots_free <= 0 or len(orders) >= caps["max_orders_per_batch"]:
            break
        amount = min(int(state.max_buy_lamports(mint) * 0.95), MAX_STAKE)
        if amount < MIN_STAKE or free < amount + tx:
            continue
        orders.append({"side": "buy", "mint": mint, "quote_lamports": amount,
                       "max_slippage_bps": 700})
        bought.add(mint)
        free -= amount + tx
        slots_free -= 1
    if batch["seq"] % 2000 == 1999:
        for mint in list(seen):
            if mint not in state.positions and batch["slot"] - seen[mint]["last"] > 8000:
                del seen[mint]
    return orders[: caps["max_orders_per_batch"]]


if __name__ == "__main__":
    makefun_bot.run(on_batch)
