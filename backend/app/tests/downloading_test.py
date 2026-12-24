from ingestion import basket
from service import backtest
from backtest import Config

report = backtest(basket("NIFTY50"), "2020-01-01", "2025-12-31",
                  Config(1_000_000, max_positions=10, stop_loss_pct=None), allow_partial=True,
                  progress=lambda done, total: print(f"{done}/{total}"))

print(len(report.result.trades), "trades")
print(report.yearly_tax)
print(report.warnings)

from tax import returns_summary

print(returns_summary(report.result.equity, report.post_tax_equity, 1_000_000))
print(report.result.trades["Reason"].value_counts())
print(report.result.trades.head(3).to_string())

print(report.prices["HDFCLIFE"].loc["2020-01-30":"2020-02-04"])