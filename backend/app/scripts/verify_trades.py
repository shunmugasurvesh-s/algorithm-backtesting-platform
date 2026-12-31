"""Rebuild SMA crossover trade dates independently and compare with the engine."""
import pandas as pd

from backtest import Config
from ingestion.store import read_prices
from service import backtest

TICKER, START, END, FAST, SLOW = "NIFTYBEES", "2017-01-30", "2026-12-29", 30, 50

# No stop or target, so only crossovers can open or close trades
report = backtest([TICKER], START, END,
                  Config(1_000_000, max_positions=1, stop_loss_pct=None),
                  params={"fast_window": FAST, "slow_window": SLOW})

df = read_prices(TICKER)[0].loc[:END]
fast, slow = df["Close"].rolling(FAST).mean(), df["Close"].rolling(SLOW).mean()
above = fast > slow
cross = above.ne(above.shift()) & slow.shift().notna()
act = cross.shift(1, fill_value=False)
up = above.shift(1, fill_value=False)
buys = df.index[act & up & (df.index >= pd.Timestamp(START))]
sells = df.index[act & ~up & (df.index > buys[0])]

trades, still_open = report.result.trades, report.result.open_positions
engine_buys = set(trades["Entry Date"]) | set(still_open["Entry Date"])
engine_sells = set(trades["Exit Date"])

for name, mine, theirs in (("BUY", set(buys), engine_buys), ("SELL", set(sells), engine_sells)):
    print(f"{name}: check {len(mine)}, engine {len(theirs)}, match {mine == theirs}")
    print("  only in check :", [str(d.date()) for d in sorted(mine - theirs)][:10])
    print("  only in engine:", [str(d.date()) for d in sorted(theirs - mine)][:10])
