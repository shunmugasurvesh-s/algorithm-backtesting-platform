"""Common contract for every strategy.

A strategy only turns price data into signals. Position sizing, stop-loss,
order execution, FIFO matching and tax belong to the backtest engine.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass
from enum import IntEnum
from typing import Any, ClassVar

import pandas as pd


class Signal(IntEnum):
    SELL = -1
    HOLD = 0
    BUY = 1


@dataclass(frozen=True)
class Param:
    """One user-tweakable parameter. The UI builds its input fields from this."""
    name: str
    label: str
    type: type
    default: Any
    min: float | None = None
    max: float | None = None

    def validate(self, value: Any) -> Any:
        if self.type is int:
            # Reject 30.5 and True instead of silently converting them
            if isinstance(value, bool) or float(value) != int(float(value)):
                raise ValueError(f"{self.name} must be a whole number, got {value!r}")
            value = int(float(value))
        else:
            value = self.type(value)
        if self.min is not None and value < self.min:
            raise ValueError(f"{self.name} must be >= {self.min}")
        if self.max is not None and value > self.max:
            raise ValueError(f"{self.name} must be <= {self.max}")
        return value


class Strategy(ABC):
    # Metadata each subclass must define (shown on the Strategy Library screen)
    key: ClassVar[str]
    name: ClassVar[str]
    category: ClassVar[str]
    description: ClassVar[str]
    params_spec: ClassVar[tuple[Param, ...]] = ()

    required_columns: ClassVar[tuple[str, ...]] = ("Open", "High", "Low", "Close", "Volume")

    def __init__(self, **params: Any) -> None:
        specs = {p.name: p for p in self.params_spec}
        unknown = params.keys() - specs.keys()
        if unknown:
            raise ValueError(f"Unknown parameter(s): {', '.join(sorted(unknown))}")
        self.params = {n: s.validate(params.get(n, s.default)) for n, s in specs.items()}
        self.validate_params()

    def validate_params(self) -> None:
        """Override for rules that involve more than one parameter."""

    @property
    @abstractmethod
    def warmup_bars(self) -> int:
        """Bars needed before the first possible signal."""

    @property
    def indicator_columns(self) -> tuple[str, ...]:
        """Columns to overlay on the price chart."""
        return ()

    @abstractmethod
    def compute_indicators(self, data: pd.DataFrame) -> pd.DataFrame:
        """Add indicator columns. `data` is already a copy."""

    @abstractmethod
    def compute_signals(self, data: pd.DataFrame) -> pd.Series:
        """Return Signal values. Row t may only use rows <= t."""

    def run(self, ohlcv: pd.DataFrame) -> pd.DataFrame:
        """Entry point for the engine. Call once per security."""
        missing = set(self.required_columns) - set(ohlcv.columns)
        if missing:
            raise ValueError(f"Missing columns: {', '.join(sorted(missing))}")
        if not (ohlcv.index.is_monotonic_increasing and ohlcv.index.is_unique):
            raise ValueError("Index must be unique timestamps in ascending order")
        if ohlcv["Close"].isna().any():
            raise ValueError("`Close` has missing values; clean the data first")

        data = self.compute_indicators(ohlcv.copy())
        data["Signal"] = self.compute_signals(data).astype("int8")
        return data

    @classmethod
    def describe(cls) -> dict:
        """JSON-safe metadata for the API."""
        return {
            "key": cls.key,
            "name": cls.name,
            "category": cls.category,
            "description": cls.description,
            "params": [{**asdict(p), "type": p.type.__name__} for p in cls.params_spec],
        }


STRATEGIES: dict[str, type[Strategy]] = {}


def register(cls: type[Strategy]) -> type[Strategy]:
    if cls.key in STRATEGIES:
        raise ValueError(f"Duplicate strategy key: {cls.key}")
    STRATEGIES[cls.key] = cls
    return cls


def create_strategy(key: str, params: dict | None = None) -> Strategy:
    if key not in STRATEGIES:
        raise ValueError(f"Unknown strategy: {key}")
    return STRATEGIES[key](**(params or {}))
