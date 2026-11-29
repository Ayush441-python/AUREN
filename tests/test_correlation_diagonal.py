"""Corr(X, X) is 1.0 even when X has zero variance.

A dollar-pegged stablecoin or a halted ticker has constant prices, so its daily returns are all
0.0 and pandas' `.corr()` returns NaN for that asset's entire row and column -- including the
diagonal, because the sample standard deviation in the denominator is 0. The caller in
backend/app/services/analytics.py fills NaN with 0.0 to mean "undefined correlation", which turned
the diagonal into Corr(X, X) = 0.0: a matrix that is not a correlation matrix, is not
positive-semidefinite, and displays 0.00 where the UI claims 1.00.

`engine.metrics.correlation` now restores the diagonal (and symmetrises the zero-variance rows) so
that filling the remaining NaN with 0.0 is safe for every caller.
"""

import numpy as np
import pandas as pd
import pytest

from engine.metrics import correlation, high_pairs


def _flat_frame(n=60):
    idx = pd.bdate_range("2024-01-01", periods=n)
    return pd.DataFrame(
        {
            "USDC": 1.0,
            "NVDA": np.linspace(100.0, 120.0, n),
            # A different shape from NVDA's ramp so the two are genuinely uncorrelated-ish.
            "GLD": 200.0 + np.sin(np.arange(n) / 3.0),
        },
        index=idx,
    )


def test_zero_variance_series_keeps_a_unit_diagonal():
    corr = correlation(_flat_frame(), ["USDC", "NVDA", "GLD"])
    # Before the fix this was 0.0 after the caller's fillna(0.0); NaN in the raw frame.
    for t in corr.columns:
        assert corr.loc[t, t] == pytest.approx(1.0), t


def test_filling_nan_with_zero_still_yields_a_valid_matrix():
    corr = correlation(_flat_frame(), ["USDC", "NVDA", "GLD"]).fillna(0.0)
    assert list(np.diag(corr.values)) == [1.0, 1.0, 1.0]
    # Symmetric, as a correlation matrix must be.
    assert np.allclose(corr.values, corr.values.T)
    # The defined pairs are untouched (a linear ramp against a sine wave is not +/-1).
    assert abs(corr.loc["NVDA", "GLD"]) < 0.9


def test_undefined_off_diagonal_stays_undefined_rather_than_zero():
    corr = correlation(_flat_frame(), ["USDC", "NVDA"])
    # We do not invent a relationship; the caller's fillna(0.0) is the documented convention.
    assert np.isnan(corr.loc["USDC", "NVDA"])
    assert np.isnan(corr.loc["NVDA", "USDC"])


def test_high_pairs_is_unaffected_by_the_filled_diagonal():
    corr = correlation(_flat_frame(), ["USDC", "NVDA", "GLD"]).fillna(0.0)
    pairs = high_pairs(corr, threshold=0.7)
    # high_pairs only reports positive co-movement, so the flat asset must not appear in any pair.
    assert all("USDC" not in pair for pair, _, _ in pairs)
    assert pairs == []


def test_normal_matrix_is_unchanged():
    idx = pd.bdate_range("2024-01-01", periods=5)
    prices = pd.DataFrame({"A": [100, 101, 103, 102, 105], "B": [200, 202, 206, 204, 210]}, index=idx)
    corr = correlation(prices, ["A", "B"])
    assert corr.loc["A", "B"] == pytest.approx(1.0)
    assert corr.loc["A", "A"] == pytest.approx(1.0)
    assert high_pairs(corr) == [("A", "B", 1.0)]


def test_all_constant_book_is_a_clean_identity():
    idx = pd.bdate_range("2024-01-01", periods=30)
    prices = pd.DataFrame({"USDC": 1.0, "DAI": 1.0}, index=idx)
    corr = correlation(prices, ["USDC", "DAI"]).fillna(0.0)
    assert corr.loc["USDC", "USDC"] == 1.0
    assert corr.loc["DAI", "DAI"] == 1.0
    assert corr.loc["USDC", "DAI"] == 0.0
