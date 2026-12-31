import pandas as pd
import pytest

from backtest import Config, run_backtest
from strategies import create_strategy


class BuyOnce:
    """Signals BUY on the first bar, so the fill is at the second bar's Open."""

    def run(self, data):
        data = data.copy()
        data["Signal"] = [1] + [0] * (len(data) - 1)
        return data


FLAT = [100, 101, 99, 100]


@pytest.mark.parametrize("bar, exit_price", [
    ([95, 96, 85, 90], 90),     # stop touched during the bar
    ([80, 82, 78, 81], 80),     # gap below the stop fills at the open
    ([105, 130, 104, 125], 120),  # target
    ([100, 130, 80, 100], 90),  # both in one bar: stop wins
])
def test_fill_rules(bar, exit_price):
    data = pd.DataFrame([FLAT, FLAT, bar], columns=["Open", "High", "Low", "Close"],
                        index=pd.date_range("2025-01-01", periods=3))
    config = Config(100_000, stop_loss_pct=0.1, take_profit_pct=0.2, fee_pct=0, slippage_pct=0)
    trades = run_backtest({"X": data}, BuyOnce(), config).trades
    assert trades["Qty"][0] == 200  # 2% of equity at risk with a 10% stop
    assert trades["Exit Price"][0] == pytest.approx(exit_price)


@pytest.mark.parametrize("allocation", ["shared", "equal"])
def test_final_equity_matches_trades(prices, allocation):
    config = Config(1_000_000, allocation=allocation)
    result = run_backtest({"X": prices}, create_strategy("sma_crossover"), config)
    expected = (config.initial_capital + result.trades["Net PnL"].sum()
                + result.open_positions["Unrealized PnL"].sum())
    assert result.equity.iloc[-1] == pytest.approx(expected)
