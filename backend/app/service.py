"""One call for the API layer: data -> strategy -> engine -> tax."""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from backtest import Config, Result, run_backtest
from ingestion import load_instruments, load_many
from strategies import create_strategy
from tax import TaxConfig, apply_tax


@dataclass
class Report:
    result: Result
    lots: pd.DataFrame
    yearly_tax: pd.DataFrame
    post_tax_equity: pd.Series
    prices: dict[str, pd.DataFrame]   # with indicators and Signal, for the chart
    warnings: list[str]


def backtest(tickers: list[str], start: str, end: str, config: Config,
             tax: TaxConfig | None = None, strategy_key: str = "sma_crossover",
             params: dict | None = None, allow_partial: bool = False,
             progress=None) -> Report:
    """Use allow_partial=True for baskets; False asks the user about failures."""
    strategy = create_strategy(strategy_key, params)
    known = {i["symbol"]: i["type"] for i in load_instruments()}
    unknown = [t for t in tickers if t not in known]
    if unknown:
        raise ValueError(f"Unsupported tickers: {unknown}")

    data, failed, warnings = load_many(tickers, start, end, strategy.warmup_bars, progress)
    if failed and not allow_partial:
        raise ValueError(f"No data for: {failed}")
    warnings += [f"{t}: skipped, no data" for t in failed]

    types = {t: known[t] for t in data}
    result = run_backtest(data, strategy, config, start=start, end=end)
    lots, yearly, post_tax = apply_tax(result.trades, result.equity, types, tax)
    prices = {t: strategy.run(df).loc[start:end] for t, df in data.items()}
    return Report(result, lots, yearly, post_tax, prices, warnings)