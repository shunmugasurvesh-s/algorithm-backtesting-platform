import pandas as pd

from metrics.performance import curve_metrics, trade_stats


def test_drawdown_counts_from_starting_capital():
    curve = pd.Series([90.0, 120.0, 60.0], index=pd.date_range("2025-01-01", periods=3))
    assert curve_metrics(curve, 100, 0.0)["Max Drawdown %"] == -50


def test_trade_stats():
    trades = pd.DataFrame({
        "Net PnL": [100.0, -50.0, -50.0, 200.0], "Qty": 1, "Entry Price": 1000.0,
        "Holding Days": 5, "Exit Date": pd.date_range("2025-01-01", periods=4)})
    stats = trade_stats(trades)
    assert stats["Win Rate %"] == 50
    assert stats["Profit Factor"] == 3
    assert stats["Max Consecutive Losses"] == 2
