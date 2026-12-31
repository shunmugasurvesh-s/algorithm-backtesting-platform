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


def compare(tickers: list[str], start: str, end: str, config: Config,
            choices: list[tuple[str, dict | None]], tax: TaxConfig | None = None,
            allow_partial: bool = False, progress=None) -> list[Report]:
    """Run several (strategy_key, params) choices on the same data."""
    strategies = [create_strategy(key, params) for key, params in choices]
    known = {i["symbol"]: i["type"] for i in load_instruments()}
    unknown = [t for t in tickers if t not in known]
    if unknown:
        raise ValueError(f"Unsupported tickers: {unknown}")

    warmup = max(s.warmup_bars for s in strategies)
    data, failed, warnings = load_many(tickers, start, end, warmup, progress)
    if failed and not allow_partial:
        raise ValueError(f"No data for: {failed}")
    warnings += [f"{t}: skipped, no data" for t in failed]
    types = {t: known[t] for t in data}

    reports = []
    for strategy in strategies:
        result = run_backtest(data, strategy, config, start=start, end=end)
        lots, yearly, post_tax = apply_tax(result.trades, result.equity, types, tax)
        prices = {t: strategy.run(df).loc[start:end] for t, df in data.items()}
        reports.append(Report(result, lots, yearly, post_tax, prices, warnings))
    return reports


def backtest(tickers: list[str], start: str, end: str, config: Config,
             tax: TaxConfig | None = None, strategy_key: str = "sma_crossover",
             params: dict | None = None, allow_partial: bool = False,
             progress=None) -> Report:
    """Single-strategy run."""
    return compare(tickers, start, end, config, [(strategy_key, params)], tax,
                   allow_partial, progress)[0]
