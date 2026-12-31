from __future__ import annotations

import pandas as pd

from .base import Param, Signal, Strategy, register


@register
class RSIReversion(Strategy):
    key = "rsi_reversion"
    name = "RSI Mean Reversion"
    category = "Mean Reversion"
    description = ("BUY when RSI climbs back above the oversold level; "
                   "SELL when it rises above the exit level.")
    params_spec = (
        Param("period", "RSI period (candles)", int, 14, min=2, max=100),
        Param("oversold", "Oversold level", int, 30, min=1, max=99),
        Param("exit_level", "Exit level", int, 55, min=2, max=99),
    )

    def validate_params(self) -> None:
        if self.params["oversold"] >= self.params["exit_level"]:
            raise ValueError("oversold must be below exit_level")

    @property
    def warmup_bars(self) -> int:
        return self.params["period"] * 10  # lets Wilder smoothing settle

    @property
    def indicator_columns(self) -> tuple[str, ...]:
        return (f"rsi_{self.params['period']}",)

    def compute_indicators(self, data: pd.DataFrame) -> pd.DataFrame:
        period = self.params["period"]
        change = data["Close"].diff()
        smooth = dict(alpha=1 / period, min_periods=period, adjust=False)  # Wilder
        gain = change.clip(lower=0).ewm(**smooth).mean()
        loss = (-change.clip(upper=0)).ewm(**smooth).mean()
        data[self.indicator_columns[0]] = 100 * gain / (gain + loss)
        return data

    def compute_signals(self, data: pd.DataFrame) -> pd.Series:
        rsi = data[self.indicator_columns[0]]
        previous = rsi.shift(1)
        signals = pd.Series(Signal.HOLD, index=data.index)
        for level, value in ((self.params["oversold"], Signal.BUY),
                             (self.params["exit_level"], Signal.SELL)):
            signals[(previous <= level) & (rsi > level)] = value
        return signals
