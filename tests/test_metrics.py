import pandas as pd
import pytest
from engine.metrics import (
    return_shape,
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

from math import sqrt


@pytest.mark.parametrize("direction", [-1, 1])
def test_return_shape_uses_empirical_horizon_distributions(direction):
    sample = pd.Series([0.0] * 32)
    sample.iloc[15] = direction * 0.125
    result = return_shape(sample)
    for horizon, n, hits in (("1", 32, 1), ("10", 23, 10)):
        p = hits / n
        variance = p * (1 - p)
        g1 = direction * (1 - 2 * p) / sqrt(variance)
        g2 = 1 / variance - 6
        expected_skew = sqrt(n * (n - 1)) / (n - 2) * g1
        expected_excess = (n - 1) * ((n + 1) * g2 + 6) / ((n - 2) * (n - 3))
        assert result[horizon]["skewness"] == pytest.approx(expected_skew)
        assert result[horizon]["excess_kurtosis"] == pytest.approx(expected_excess)
    assert result["21"] == {"skewness": None, "excess_kurtosis": None}


def test_return_shape_minimum_sample_for_each_estimator():
    result = return_shape(pd.Series([-0.01, 0.0, 0.01]))
    assert result["1"]["skewness"] == pytest.approx(0)
    assert result["1"]["excess_kurtosis"] is None
    assert result["10"] == {"skewness": None, "excess_kurtosis": None}
