import pandas as pd
import pytest

from tax import TaxConfig
from tax.tax_slab import classify, year_tax


def tax(stcg, ltcg, carried=(), year=2025):
    return year_tax(stcg, ltcg, list(carried), year, TaxConfig())


def test_rates_and_exemption():
    assert tax(100_000, 0)[0] == pytest.approx(20_800)
    assert tax(0, 225_000)[0] == pytest.approx(13_000)


def test_long_term_loss_cannot_reduce_short_term_gain():
    amount, carried = tax(100_000, -50_000)
    assert amount == pytest.approx(20_800)
    assert carried == [[2025, "LT", 50_000]]


def test_losses_expire_after_eight_years():
    assert tax(100_000, 0, [[2017, "ST", 100_000]])[0] == 0
    assert tax(100_000, 0, [[2016, "ST", 100_000]])[0] == pytest.approx(20_800)


@pytest.mark.parametrize("sold, category", [("2025-05-01", "STCG"), ("2025-05-02", "LTCG")])
def test_holding_period(sold, category):
    lot = pd.DataFrame([{"Ticker": "X", "Qty": 1, "Entry Price": 1.0, "Exit Price": 1.0,
                         "Entry Date": pd.Timestamp("2024-05-01"),
                         "Exit Date": pd.Timestamp(sold), "Net PnL": 1.0}])
    assert classify(lot, {"X": "EQUITY"}, TaxConfig())["Tax Category"][0] == category
