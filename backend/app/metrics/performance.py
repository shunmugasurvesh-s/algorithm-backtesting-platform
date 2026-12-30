"""Validation metrics. Reads the engine's output; never changes it.

Every headline figure is "after liquidation": open positions are sold on the
last day (with costs) and taxed, so strategy and buy-and-hold are comparable.
"""
from __future__ import annotations

from math import floor

import numpy as np
import pandas as pd

from tax.tax_slab import TaxConfig, apply_tax

TRADING_DAYS = 252


def liquidate(trades, open_positions, equity, config):
    """Return (all trades incl. forced exits, equity net of exit costs)."""
    equity = equity.astype(float).copy()
    rows, exit_date = [], equity.index[-1]
    for _, p in open_positions.iterrows():
        qty, entry, close = p["Qty"], p["Entry Price"], p["Last Close"]
        price = close * (1 - config.slippage_pct)
        exit_fee = qty * price * config.fee_pct
        entry_fee = qty * (close - entry) - p["Unrealized PnL"]
        fees, gross = entry_fee + exit_fee, qty * (price - entry)
        rows.append({"Ticker": p["Ticker"], "Qty": qty, "Entry Date": p["Entry Date"],
                     "Entry Price": entry, "Exit Date": exit_date, "Exit Price": price,
                     "Holding Days": (exit_date - p["Entry Date"]).days, "Fees": fees,
                     "Gross PnL": gross, "Net PnL": gross - fees, "Reason": "liquidation"})
        equity.iloc[-1] -= qty * (close - price) + exit_fee
    if rows:
        extra = pd.DataFrame(rows)
        trades = extra if trades.empty else pd.concat([trades, extra], ignore_index=True)
    return trades, equity


def curve_metrics(curve, initial_capital, risk_free):
    # Prepend the starting capital so a first-day loss counts
    values = np.r_[initial_capital, curve.to_numpy(dtype=float)]
    returns = values[1:] / values[:-1] - 1
    excess = returns - ((1 + risk_free) ** (1 / TRADING_DAYS) - 1)
    drawdown = values / np.maximum.accumulate(values) - 1
    years = (curve.index[-1] - curve.index[0]).days / 365.25
    growth = values[-1] / initial_capital
    cagr = growth ** (1 / years) - 1 if years >= 1 and growth > 0 else None
    std = excess.std(ddof=1) if len(excess) > 1 else 0.0
    downside = np.sqrt(np.mean(np.minimum(excess, 0) ** 2))
    max_dd = drawdown.min()
    return {
        "Final Value": values[-1],
        "Total Return %": (growth - 1) * 100,
        "CAGR %": None if cagr is None else cagr * 100,
        "Max Drawdown %": max_dd * 100,
        "Sharpe": excess.mean() / std * np.sqrt(TRADING_DAYS) if std > 0 else None,
        "Sortino": excess.mean() / downside * np.sqrt(TRADING_DAYS) if downside > 0 else None,
        "Calmar": cagr / abs(max_dd) if cagr is not None and max_dd < 0 else None,
    }


def trade_stats(trades):
    if trades.empty:
        return {"Closed Trades": 0}
    pnl = trades.sort_values("Exit Date", kind="stable")["Net PnL"]
    pct = trades["Net PnL"] / (trades["Qty"] * trades["Entry Price"]) * 100
    wins, losses = pnl[pnl > 0], pnl[pnl <= 0]
    gross_loss = -losses.sum()
    streak = longest = 0
    for value in pnl:
        streak = streak + 1 if value <= 0 else 0
        longest = max(longest, streak)
    return {
        "Closed Trades": len(pnl),
        "Win Rate %": len(wins) / len(pnl) * 100,
        "Profit Factor": wins.sum() / gross_loss if gross_loss > 0 else None,
        "Avg Win / Avg Loss": (wins.mean() / -losses.mean()
                               if len(wins) and gross_loss > 0 else None),
        "Best Trade": pnl.max(), "Best Trade %": pct.max(),
        "Worst Trade": pnl.min(), "Worst Trade %": pct.min(),
        "Max Consecutive Losses": longest,
        "Avg Holding Days": trades["Holding Days"].mean(),
    }


def buy_and_hold(prices, dates, config):
    """Equal money in each ticker, bought at its first Open and held."""
    slot = config.initial_capital / len(prices)
    cash = pd.Series(float(config.initial_capital), index=dates)
    holdings = pd.Series(0.0, index=dates)
    positions = []
    for ticker, df in prices.items():
        first = df.index[0]
        price = df["Open"].iloc[0] * (1 + config.slippage_pct)
        qty = floor(slot / (price * (1 + config.fee_pct)))
        if qty < 1:
            continue
        fee = qty * price * config.fee_pct
        closes = df["Close"].reindex(dates).ffill()
        cash.loc[first:] -= qty * price + fee
        holdings += (closes * qty).fillna(0)
        last = closes.iloc[-1]
        positions.append({"Ticker": ticker, "Qty": qty, "Entry Date": first,
                          "Entry Price": price, "Last Close": last,
                          "Unrealized PnL": qty * (last - price) - fee})
    return cash + holdings, pd.DataFrame(positions)


def evaluate(report, types, config, tax_cfg=None, risk_free=0.065):
    """`report` comes from service.backtest(); `types` maps ticker -> EQUITY/ETF."""
    tax_cfg = tax_cfg or TaxConfig()
    result = report.result
    hold_equity, hold_positions = buy_and_hold(report.prices, result.equity.index, config)

    summary, curves = {}, {}
    for name, trades, positions, equity in (
            ("Strategy", result.trades, result.open_positions, result.equity),
            ("Buy and Hold", result.trades.iloc[0:0], hold_positions, hold_equity)):
        all_trades, pre = liquidate(trades, positions, equity, config)
        lots, yearly, post = apply_tax(all_trades, pre, types, tax_cfg)
        if name == "Strategy":  # includes the final sale, matching Total Tax
            strategy_lots, strategy_tax = lots, yearly
        column = {}
        for label, curve in (("Pre Tax", pre), ("Post Tax", post)):
            stats = curve_metrics(curve, config.initial_capital, risk_free)
            column.update({f"{label} {k}": v for k, v in stats.items()})
            curves[f"{name} {label}"] = curve
        column["Total Tax"] = yearly["Tax"].sum()
        summary[name] = column

    # Strategy trading costs, including the final liquidation
    fills, slip = result.fills, config.slippage_pct
    sign = np.where(fills["Side"] == "BUY", 1, -1)
    open_value = (result.open_positions["Qty"] * result.open_positions["Last Close"]).sum()
    summary["Strategy"]["Brokerage"] = (
        fills["Fee"].sum() + open_value * (1 - slip) * config.fee_pct)
    summary["Strategy"]["Slippage"] = (
        (fills["Value"] * slip / (1 + sign * slip)).sum() + open_value * slip)

    per_ticker = pd.DataFrame(
        [{"Ticker": t, "Net PnL": g["Net PnL"].sum(), **trade_stats(g)}
         for t, g in result.trades.groupby("Ticker")])
    return {
        "summary": pd.DataFrame(summary),
        "lots": strategy_lots,
        "yearly_tax": strategy_tax,
        "trade_stats": trade_stats(result.trades),  # strategy exits only
        "per_ticker": per_ticker,
        "curves": pd.DataFrame(curves),
    }
