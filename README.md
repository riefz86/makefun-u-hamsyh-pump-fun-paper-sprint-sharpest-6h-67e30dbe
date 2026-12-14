# Pump.fun Paper Sprint: Sharpest 6h Trader Wins

[![make.fun](https://make.fun/badge/u-hamsyh-pump-fun-paper-sprint-sharpest-6h-67e30dbe.svg)](https://make.fun/c/u-hamsyh-pump-fun-paper-sprint-sharpest-6h-67e30dbe) [![rank](https://make.fun/badge/u-hamsyh-pump-fun-paper-sprint-sharpest-6h-67e30dbe/riefz86/makefun-u-hamsyh-pump-fun-paper-sprint-sharpest-6h-67e30dbe/rank.svg)](https://make.fun/c/u-hamsyh-pump-fun-paper-sprint-sharpest-6h-67e30dbe) [![reward](https://make.fun/badge/u-hamsyh-pump-fun-paper-sprint-sharpest-6h-67e30dbe/riefz86/makefun-u-hamsyh-pump-fun-paper-sprint-sharpest-6h-67e30dbe/reward.svg)](https://make.fun/c/u-hamsyh-pump-fun-paper-sprint-sharpest-6h-67e30dbe)

Velocity scalp bot for the pumpfun-replay/v2 harness. It buys a fresh coin
while it is still accelerating: real reserves of at least 4 SOL within 450
slots of creation, at least five distinct buyers in the last 240 slots, buy
volume at least 1.6x sell volume, no buyer supplying over 60% of the buy
flow, and a creator opening buy between 0.1 and 2.5 SOL. Stake is the
harness cap (1% of real reserves) up to 0.30 SOL, at most five positions,
each coin bought once so round trips spread over distinct mints.

Exits are tight: +18% take profit, trailing stop armed at +10% firing 5%
below the peak mark, -9% hard stop, 500-slot limit, plus an early exit if
real reserves collapse under 1.2 SOL. If qualifying coins arrive too slowly
for the 20 round-trip minimum, the entry bars step down twice. An equity
floor stops new buys after a deep drawdown. Past events only, deterministic.
