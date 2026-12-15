import pandas as pd

from engine.liquidity import days_to_exit


def test_days_to_exit_short_position_is_positive():
    positions = pd.Series({"AAPL": -100_000.0, "MSFT": 200_000.0})
    adv = pd.Series({"AAPL": 1_000_000.0, "MSFT": 1_000_000.0})
    out = days_to_exit(positions, adv, participation=0.10)
    assert out["AAPL"] == 1.0
    assert out["MSFT"] == 2.0


def test_days_to_exit_never_negative():
    positions = pd.Series({"X": -500_000.0})
    adv = pd.Series({"X": 200_000.0})
    out = days_to_exit(positions, adv, participation=0.10)
    assert out["X"] == 25.0
