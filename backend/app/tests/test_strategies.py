import pytest

from strategies import STRATEGIES, create_strategy


@pytest.mark.parametrize("key", sorted(STRATEGIES))
def test_no_lookahead(key, prices):
    strategy = create_strategy(key)
    full = strategy.run(prices)["Signal"]
    for cut in (250, 500):
        assert strategy.run(prices.iloc[:cut])["Signal"].equals(full.iloc[:cut])
    assert full.abs().sum() > 0  # the check is meaningless without signals


@pytest.mark.parametrize("key, params", [
    ("sma_crossover", {"fast_window": 50, "slow_window": 30}),
    ("sma_crossover", {"fast_window": 30.5}),
    ("rsi_reversion", {"oversold": 60, "exit_level": 55}),
    ("sma_crossover", {"typo": 1}),
])
def test_bad_parameters_are_rejected(key, params):
    with pytest.raises(ValueError):
        create_strategy(key, params)
