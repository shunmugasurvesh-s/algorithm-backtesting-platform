"""Capital gains tax on NSE equity shares and equity ETFs (resident individual).

Tax year 2026-27 rates are applied to every year in the backtest.
Assumes the strategy is the user's only source of capital gains, so the full
LTCG exemption is available to it. Intraday trades are not handled.
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

EQUITY_SHARE, EQUITY_ETF = "EQUITY", "ETF"


@dataclass(frozen=True)
class TaxConfig:
    stcg_rate: float = 0.20
    ltcg_rate: float = 0.125
    ltcg_exemption: float = 125_000      # per tax year
    cess: float = 0.04
    surcharge: float = 0.0               # capped at 15% for these gains
    stt_rate: float = 0.001              # equity shares, each side
    carry_forward_years: int = 8


def tax_year(date: pd.Timestamp) -> int:
    """Indian tax year runs April to March; 2025 means 2025-26."""
    return date.year if date.month >= 4 else date.year - 1


def classify(trades: pd.DataFrame, types: dict[str, str], cfg: TaxConfig) -> pd.DataFrame:
    bad = {t for t in trades["Ticker"] if types.get(t) not in (EQUITY_SHARE, EQUITY_ETF)}
    if bad:
        raise ValueError(f"Type must be {EQUITY_SHARE} or {EQUITY_ETF} for: {sorted(bad)}")

    categories, gains, years = [], [], []
    for _, lot in trades.iterrows():
        # Long-term means held for MORE than 12 calendar months
        long_term = lot["Exit Date"] > lot["Entry Date"] + pd.DateOffset(months=12)
        gain = lot["Net PnL"]
        if types[lot["Ticker"]] == EQUITY_SHARE:  # STT is not deductible
            gain += cfg.stt_rate * lot["Qty"] * (lot["Entry Price"] + lot["Exit Price"])
        categories.append("LTCG" if long_term else "STCG")
        gains.append(gain)
        years.append(tax_year(lot["Exit Date"]))

    lots = trades.copy()
    lots["Tax Category"] = categories
    lots["Taxable Gain"] = gains
    lots["Tax Year"] = years
    return lots


def year_tax(stcg: float, ltcg: float, carried: list, year: int, cfg: TaxConfig):
    """Tax for one year. `carried` holds [origin_year, "ST"|"LT", amount]."""
    st, lt = max(stcg, 0.0), max(ltcg, 0.0)
    st_loss, lt_loss = max(-stcg, 0.0), max(-ltcg, 0.0)

    # Current year: a short-term loss can also reduce long-term gains.
    # A long-term loss can never reduce short-term gains.
    used = min(st_loss, lt)
    lt, st_loss = lt - used, st_loss - used

    # Brought forward: drop expired, use LT losses first (they are restricted),
    # then ST losses, oldest first
    carried = [list(c) for c in carried if year - c[0] <= cfg.carry_forward_years]
    for entry in sorted(carried, key=lambda c: (c[1] != "LT", c[0])):
        if entry[1] == "ST":
            used = min(entry[2], st)
            st, entry[2] = st - used, entry[2] - used
        used = min(entry[2], lt)
        lt, entry[2] = lt - used, entry[2] - used

    carried = [c for c in carried if c[2] > 0]
    carried += [[year, kind, amount]
                for kind, amount in (("ST", st_loss), ("LT", lt_loss)) if amount > 0]

    tax = st * cfg.stcg_rate + max(0.0, lt - cfg.ltcg_exemption) * cfg.ltcg_rate
    tax *= (1 + min(cfg.surcharge, 0.15)) * (1 + cfg.cess)
    return tax, carried


def apply_tax(trades: pd.DataFrame, equity: pd.Series, types: dict[str, str],
              cfg: TaxConfig | None = None):
    """Return (classified lots, yearly summary, post-tax equity curve)."""
    cfg = cfg or TaxConfig()
    lots = classify(trades, types, cfg)
    post_tax = equity.astype(float).rename("Post Tax Equity")
    years = pd.Series([tax_year(d) for d in equity.index], index=equity.index)
    carried, rows = [], []

    for year in sorted(years.unique()):
        this_year = lots[lots["Tax Year"] == year]
        net = this_year.groupby("Tax Category")["Taxable Gain"].sum()
        stcg, ltcg = float(net.get("STCG", 0)), float(net.get("LTCG", 0))
        tax, carried = year_tax(stcg, ltcg, carried, int(year), cfg)

        # Paid on the year's last bar (the final year may be partial)
        post_tax.loc[years.index[years == year][-1]:] -= tax
        rows.append({"Tax Year": f"{year}-{(year + 1) % 100:02d}",
                     "STCG": stcg, "LTCG": ltcg, "Tax": tax,
                     "Loss Carried Forward": sum(c[2] for c in carried)})

    return lots, pd.DataFrame(rows), post_tax


def returns_summary(equity: pd.Series, post_tax: pd.Series, initial_capital: float) -> dict:
    years = (equity.index[-1] - equity.index[0]).days / 365.25
    summary = {"Total Tax": float(equity.iloc[-1] - post_tax.iloc[-1])}
    for label, curve in (("Pre Tax", equity), ("Post Tax", post_tax)):
        growth = float(curve.iloc[-1]) / initial_capital
        summary[f"{label} Final Value"] = float(curve.iloc[-1])
        summary[f"{label} Return %"] = (growth - 1) * 100
        summary[f"{label} CAGR %"] = ((growth ** (1 / years) - 1) * 100
                                      if years >= 1 and growth > 0 else None)
    return summary
