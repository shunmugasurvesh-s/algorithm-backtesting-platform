from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Choice(BaseModel):
    strategy_key: str
    params: dict[str, float] = {}


class BacktestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")  # a misspelt field is an error

    strategy_key: str
    params: dict[str, float] = {}
    compare: list[Choice] = Field([], max_length=2)
    tickers: list[str] = Field(min_length=1, max_length=550)
    start: date
    end: date
    allow_partial: bool = False          # true for baskets

    initial_capital: float = Field(1_000_000, gt=0)
    allocation: Literal["shared", "equal"] = "shared"
    max_positions: int | None = Field(None, ge=1)    # None = min(10, stocks)
    risk_pct: float | None = Field(None, gt=0, le=1)  # None = no risk limit
    stop_loss_pct: float | None = Field(0.08, gt=0, lt=1)
    take_profit_pct: float | None = Field(None, gt=0)
    fee_pct: float = Field(0.001, ge=0, lt=0.1)
    slippage_pct: float = Field(0.0005, ge=0, lt=0.1)

    @model_validator(mode="after")
    def check_dates(self):
        if self.start >= self.end:
            raise ValueError("start must be before end")
        return self
