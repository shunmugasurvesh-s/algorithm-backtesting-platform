from __future__ import annotations

import numpy as np
import pandas as pd

from .base import Param, Signal, Strategy, register


@register
class SMACrossover(Strategy):
    key = "sma_crossover"
    name = "SMA Crossover"
    category = "Trend Following"
    description = (
        "BUY when the fast SMA crosses above the slow SMA; "
        "SELL when it crosses below."
    )
    params_spec = (
        Param("fast_window", "Fast SMA (candles)", int, 30, min=1, max=500),
        Param("slow_window", "Slow SMA (candles)", int, 50, min=2, max=1000),
    )

    def validate_params(self) -> None:
        if self.params["fast_window"] >= self.params["slow_window"]:
            raise ValueError("fast_window must be smaller than slow_window")

    @property
    def warmup_bars(self) -> int:
        # slow_window bars for the first SMA value, plus one to compare against
        return self.params["slow_window"] + 1

    @property
    def indicator_columns(self) -> tuple[str, ...]:
        return (f"sma_{self.params['fast_window']}", f"sma_{self.params['slow_window']}")

    def compute_indicators(self, data: pd.DataFrame) -> pd.DataFrame:
        windows = (self.params["fast_window"], self.params["slow_window"])
        for column, window in zip(self.indicator_columns, windows):
            data[column] = data["Close"].rolling(window, min_periods=window).mean()
        return data

    def compute_signals(self, data: pd.DataFrame) -> pd.Series:
        fast, slow = (data[c] for c in self.indicator_columns)

        # +1 = fast above slow, -1 = below. An exact touch (0) keeps the previous
        # side, so touching and bouncing back is not counted as a new cross.
        side = np.sign(fast - slow)
        side = side.mask(np.isclose(fast, slow, rtol=1e-12, atol=0), 0)
        side = side.replace(0, np.nan).ffill()

        change = side.diff()  # NaN during warm-up, so no false first signal
        signals = pd.Series(Signal.HOLD, index=data.index)
        signals[change == 2] = Signal.BUY
        signals[change == -2] = Signal.SELL
        return signals
