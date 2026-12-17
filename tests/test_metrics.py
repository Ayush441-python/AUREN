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


def test_volatility_annualizes_crypto_calendar_by_365_and_equities_by_252():
    import numpy as np

    daily = [0.01, -0.01] * 20
    weekday_idx = pd.bdate_range("2025-01-01", periods=len(daily))
    calendar_idx = pd.date_range("2025-01-01", periods=len(daily), freq="D")

    pr_eq = pd.Series(daily, index=weekday_idx)
    pr_crypto = pd.Series(daily, index=calendar_idx)

    assert volatility(pr_eq) == pytest.approx(pr_eq.std() * np.sqrt(252))
    assert volatility(pr_crypto) == pytest.approx(pr_crypto.std() * np.sqrt(365))
    assert volatility(pr_crypto, periods_per_year=252) == pytest.approx(pr_crypto.std() * np.sqrt(252))


def test_load_aligned_prices_drops_all_nan_weekend_rows_for_equities():
    import numpy as np
    from backend.app.services.analytics import load_aligned_prices
    from engine.metrics import portfolio_returns

    # Pure equity should NOT inherit synthetic 0% weekend returns from crypto calendar rows
    aligned = load_aligned_prices(["GOOGL"], "2y")
    assert not (aligned.index.dayofweek >= 5).any()

    pr_eq = portfolio_returns(aligned, pd.Series({"GOOGL": 1.0}))
    vol_eq = volatility(pr_eq)
    assert vol_eq == pytest.approx(float(pr_eq.std() * np.sqrt(252)))
    assert vol_eq > 0.30  # GOOGL true 2y annualised vol (~33.3%) exceeds 30% high-vol rule

    # Mixed 99.9% GOOGL + 0.1% BTC-USD must remain continuous with pure GOOGL (no -17% cliff)
    mixed = load_aligned_prices(["GOOGL", "BTC-USD"], "2y")
    pr_mixed = portfolio_returns(mixed, pd.Series({"GOOGL": 0.999, "BTC-USD": 0.001}))
    vol_mixed = volatility(pr_mixed)
    assert abs(vol_mixed - vol_eq) < 0.01

