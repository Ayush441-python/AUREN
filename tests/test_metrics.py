import pandas as pd
import pytest
from engine.metrics import (
    concentration,
    volatility,
    max_drawdown,
    correlation,
    high_pairs,
    sector_exposure,
)
from engine.score import risk_score
from engine.stress import stress


def test_equal_weights_effective_assets():
    w = pd.Series([0.25] * 4, index=list("ABCD"))
    assert concentration(w)["effective_assets"] == pytest.approx(4)


def test_drawdown_known_case():
    pr = pd.Series([0.10, -0.50, 0.20])  # 1.10 -> 0.55 -> 0.66
    assert max_drawdown(pr) == pytest.approx(-0.5)


def test_no_swings_no_volatility():
    assert volatility(pd.Series([0.01] * 10)) == pytest.approx(0)


def test_perfectly_correlated_assets():
    prices = pd.DataFrame(
        {"A": [100, 101, 103, 102, 105], "B": [200, 202, 206, 204, 210]}
    )  # B = 2 x A
    corr = correlation(prices, ["A", "B"])
    assert corr.loc["A", "B"] == pytest.approx(1.0)


def test_high_pairs_finds_the_pair():
    prices = pd.DataFrame(
        {"A": [100, 101, 103, 102, 105], "B": [200, 202, 206, 204, 210]}
    )
    corr = correlation(prices, ["A", "B"])
    assert high_pairs(corr) == [("A", "B", 1.0)]


def test_safe_portfolio_scores_zero():
    conc = {"top_weight": 0.10, "effective_assets": 10}
    score, level, hits = risk_score(conc, 0.10, -0.05, [], 0.20)
    assert score == 0 and level == "Low" and hits == []


def test_worst_case_scores_100():
    conc = {"top_weight": 0.60, "effective_assets": 1.5}
    pairs = [("A", "B", 0.9), ("A", "C", 0.8)]
    score, level, hits = risk_score(conc, 0.50, -0.50, pairs, 0.80)
    assert score == 100 and level == "High"


def test_single_rule_adds_its_points():
    conc = {"top_weight": 0.40, "effective_assets": 10}
    score, _, hits = risk_score(conc, 0.10, -0.05, [], 0.20)
    assert score == 20 and len(hits) == 1


def test_sector_exposure_tech():
    # Day 9 test from playbook: NVDA 50% + MSFT 50% gives Big Tech = 100%
    w = pd.Series([0.5, 0.5], index=["NVDA", "MSFT"])
    exp = sector_exposure(w)
    assert exp.get("Big Tech", 0) == pytest.approx(1.0)


def test_stress_scenario():
    # Day 11 test from playbook: 50% NVDA + 50% GLD in "Big Tech falls 20%" = -10%
    w = pd.Series([0.5, 0.5], index=["NVDA", "GLD"])
    shocks = {"Big Tech": -0.20}
    assert stress(w, shocks) == pytest.approx(-0.10)


def test_drawdown_captures_first_period_loss_from_initial_capital():
    pr = pd.Series([-0.20, -0.15, 0.05])
    assert max_drawdown(pr) == pytest.approx(-0.32)


def test_volatility_annualizes_weekend_series_with_calendar_year():
    import numpy as np

    daily = [0.01, -0.01] * 20
    calendar = pd.Series(daily, index=pd.date_range("2025-01-01", periods=len(daily), freq="D"))
    weekdays = pd.Series(daily, index=pd.bdate_range("2025-01-01", periods=len(daily)))
    assert volatility(calendar) == pytest.approx(calendar.std() * np.sqrt(365))
    assert volatility(weekdays) == pytest.approx(weekdays.std() * np.sqrt(252))


def test_aligned_equity_prices_drop_all_nan_weekend_rows(monkeypatch):
    import numpy as np
    import backend.app.services.analytics as analytics

    idx = pd.date_range("2025-01-01", periods=60, freq="D")
    frame = pd.DataFrame({"AAPL": np.arange(60, dtype=float)}, index=idx)
    frame.loc[frame.index.dayofweek >= 5, "AAPL"] = np.nan
    monkeypatch.setattr(
        analytics,
        "_get_load_prices_fn",
        lambda: (lambda tickers, period="2y": frame[list(tickers)]),
    )

    aligned = analytics.load_aligned_prices(["AAPL"], "1y")
    assert not (aligned.index.dayofweek >= 5).any()
