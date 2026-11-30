import pytest
from engine.report import unverified_numbers


def test_basis_points_unit_scaling_and_flagging():
    """
    Resolves #504:
    Verify that 0.25 volatility correctly matches 25% and 2,500 basis points,
    while flagging 25 basis points (which understates volatility by 100x).
    """
    metrics = {"volatility": 0.25, "max_drawdown": -0.15}

    # 25% matches 0.25
    assert unverified_numbers("Annualized volatility is 25%.", metrics) == []

    # 25 basis points is 0.0025 (0.25%), which does NOT equal 0.25 (25%) -> must be flagged
    assert unverified_numbers("Annualized volatility is 25 basis points.", metrics) == [25.0]
    assert unverified_numbers("Annualized volatility is 25 bps.", metrics) == [25.0]

    # 2,500 basis points equals 25% (0.25) -> must pass
    assert unverified_numbers("Annualized volatility is 2,500 basis points.", metrics) == []
    assert unverified_numbers("Annualized volatility is 2500 bps.", metrics) == []


def test_standard_report_numbers_verification():
    metrics = {"volatility": 0.18, "score": 45, "effective_assets": 3.5}
    text = "The portfolio has a risk score of 45 and volatility of 18%. It behaves like 3.5 effective assets."
    assert unverified_numbers(text, metrics) == []

    # Hallucinated number 99.9%
    hallucinated = "The portfolio has volatility of 99.9%."
    assert 99.9 in unverified_numbers(hallucinated, metrics)
