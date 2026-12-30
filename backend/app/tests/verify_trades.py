"""Recompute one SMA 30/50 run by hand (no stop/target) and compare final figures."""
from math import floor

import pandas as pd

from backtest import Config
from ingestion import load_instruments
from ingestion.store import read_prices
from metrics import evaluate
from service import backtest

TICKER, START, END = "TCS", "2018-01-01", "2025-12-31"
CAPITAL, FEE, SLIP = 1_000_000, 0.001, 0.0005

# --- The application's answer ---
cfg = Config(CAPITAL, max_positions=1, stop_loss_pct=None, fee_pct=FEE, slippage_pct=SLIP)
report = backtest([TICKER], START, END, cfg)
types = {i["symbol"]: i["type"] for i in load_instruments()}
app = evaluate(report, types, cfg)["summary"]["Strategy"]

# --- Independent recalculation ---
df = read_prices(TICKER)[0].loc[:END]
jumps = df["Close"].pct_change().abs()
print("Price jumps over 30%:", [str(d.date()) for d in jumps[jumps > 0.3].index])

above = df["Close"].rolling(30).mean() > df["Close"].rolling(50).mean()
cross = above.ne(above.shift()) & df["Close"].rolling(50).mean().shift().notna()
act, up = cross.shift(1, fill_value=False), above.shift(1, fill_value=False)

cash, qty, rows = CAPITAL, 0, []


def close_trade(date, raw, why):
    global cash, qty
    price = raw * (1 - SLIP)
    cash += qty * price * (1 - FEE)
    rows[-1].update({"Exit Date": date, "Exit": price, "Why": why,
                     "Net PnL": qty * (price * (1 - FEE) - rows[-1]["Entry"] * (1 + FEE))})
    qty = 0


window = df.loc[START:]
for date, bar in window.iterrows():
    if act[date] and up[date] and qty == 0:
        price = bar["Open"] * (1 + SLIP)
        qty = floor(cash / (price * (1 + FEE)))
        cash -= qty * price * (1 + FEE)
        rows.append({"Entry Date": date, "Qty": qty, "Entry": price})
    elif act[date] and not up[date] and qty:
        close_trade(date, bar["Open"], "signal")
if qty:  # sell what is still open on the last day
    close_trade(window.index[-1], window["Close"].iloc[-1], "liquidation")

# Tax, year by year (April to March)
ledger = pd.DataFrame(rows)
stt = 0.001 if types[TICKER] == "EQUITY" else 0.0
ledger["Taxable"] = ledger["Net PnL"] + stt * ledger["Qty"] * (ledger["Entry"] + ledger["Exit"])
ledger["Long"] = ledger["Exit Date"] > ledger["Entry Date"] + pd.DateOffset(months=12)
ledger["Year"] = [d.year if d.month >= 4 else d.year - 1 for d in ledger["Exit Date"]]

losses, total_tax = [], 0.0  # losses: [year, is_long, amount]
for year, group in ledger.groupby("Year"):
    st = group.loc[~group["Long"], "Taxable"].sum()
    lt = group.loc[group["Long"], "Taxable"].sum()
    if st < 0 < lt:
        used = min(-st, lt)
        st, lt = st + used, lt - used
    gain = {False: max(st, 0), True: max(lt, 0)}
    losses = [x for x in losses if year - x[0] <= 8]
    for loss in sorted(losses, key=lambda x: (not x[1], x[0])):
        for is_long in ([True] if loss[1] else [False, True]):
            used = min(loss[2], gain[is_long])
            gain[is_long] -= used
            loss[2] -= used
    losses += [[year, is_long, -v] for is_long, v in ((False, st), (True, lt)) if v < 0]
    total_tax += (gain[False] * 0.20 + max(gain[True] - 125_000, 0) * 0.125) * 1.04

ledger.to_csv("reconcile_trades.csv", index=False)
mine = {"Pre Tax Final Value": cash, "Total Tax": total_tax,
        "Post Tax Final Value": cash - total_tax}
print(f"{len(ledger)} trades, saved to reconcile_trades.csv")
for key, value in mine.items():
    ok = abs(value - app[key]) < 1
    print(f"{key:22} check {value:14,.2f}  app {app[key]:14,.2f}  {'OK' if ok else 'MISMATCH'}")

print(ledger.groupby("Year")["Taxable"].sum())
print(report.yearly_tax)