"""Regression tests: a stablecoin leg must not be priced from a same-named equity.

`yf.download("USDC")` resolves to the OTC equity USDATA Corp (instrumentType
EQUITY, price 1.0e-4 .. 1.2e-3 USD), not to the USDC stablecoin. The engine
already special-cases USDC/USDT/DAI when building the bundled CSV cache, but
`_download()` runs before `_cached()` and only drops *empty* columns, so a live
Yahoo hit for the equity wins and the stablecoin leg inherits that equity's
returns. The result is an annualised volatility of 781.7% for a 100% USDC
portfolio (risk score 70/High) instead of ~0%.

These tests are offline: no network, no yfinance download.
"""
import math

import pandas as pd
import pytest

import engine.data as data
from engine.data import _cached
from engine.metrics import portfolio_returns, volatility

STABLES = ("USDC", "USDT", "DAI")


def _flat_series(n=120, value=1.0):
    return pd.Series([value] * n)


def test_bundled_cache_holds_stablecoins_flat():
    """_cached() must back a missing stablecoin column with a constant 1.0."""
    cached = _cached.__globals__["CACHE"]
    df = _cached(cached, ["USDC", "USDT", "DAI"])
    for t in STABLES:
        assert t in df.columns, f"{t} missing from the bundled cache"
        series = df[t].dropna()
        assert series.nunique() == 1, f"{t} is not constant: {series.unique()[:5]}"
        assert float(series.iloc[0]) == pytest.approx(1.0)


def test_stablecoin_leg_has_no_volatility():
    """A 100% USDC portfolio annualises to zero volatility, not 100s of percent."""
    prices = pd.DataFrame({"USDC": _flat_series()})
    w = pd.Series({"USDC": 1.0})
    assert volatility(portfolio_returns(prices, w)) == pytest.approx(0.0, abs=1e-12)


def test_equity_priced_stablecoin_would_be_caught():
    """The guard: a stablecoin priced off an equity's 100 -> 1200 path must fail.

    This pins the exact shape observed live (USDC 0.0001 -> 0.0012, +1100% in a
    single day) so a future refactor that lets the equity through is caught here.
    """
    prices = pd.DataFrame({"USDC": _flat_series()})
    prices.iloc[-1, prices.columns.get_loc("USDC")] = 12.0  # 1.0 -> 12.0
    w = pd.Series({"USDC": 1.0})
    vol = volatility(portfolio_returns(prices, w))
    assert vol > 1.0, "a 1,100% single-day jump must annualise far above 100%"
    assert math.isclose(vol, prices["USDC"].pct_change().dropna().std() * math.sqrt(252))


def test_mixed_portfolio_stablecoin_leg_is_neutral():
    """Adding a flat stablecoin leg must dilute, never amplify, equity volatility."""
    equity = pd.Series([100, 101, 99, 103, 102, 106, 104, 108, 107, 111], dtype=float)
    prices = pd.DataFrame({"AAPL": equity, "USDC": _flat_series(len(equity))})
    w_mix = pd.Series({"AAPL": 0.5, "USDC": 0.5})
    w_eq = pd.Series({"AAPL": 1.0})
    vol_mix = volatility(portfolio_returns(prices, w_mix))
    vol_eq = volatility(portfolio_returns(prices, w_eq))
    assert vol_mix == pytest.approx(vol_eq * 0.5, rel=1e-9)
    assert vol_mix < 1.0


def test_load_ignores_an_equity_priced_stablecoin(monkeypatch):
    """`_load` must not accept a downloaded stablecoin series at all.

    This is the live defect: yfinance answers `USDC` with the USDATA Corp equity
    (0.0001 -> 0.0012). Patching `_download` with exactly that series and asking
    `load_prices(["USDC"])` must still return a flat $1 leg.
    """
    dates = pd.date_range("2024-12-03", periods=5, freq="D")
    equity_priced = pd.DataFrame({"USDC": [1e-4, 1e-4, 1e-4, 1e-4, 1.2e-3]}, index=dates)

    monkeypatch.setattr(data, "_download", lambda field, tickers, period: equity_priced.copy())

    prices = data.load_prices(["USDC"], period="2y")
    assert list(prices.columns) == ["USDC"]
    assert prices["USDC"].nunique() == 1, f"equity series leaked: {prices['USDC'].tolist()}"
    assert float(prices["USDC"].iloc[-1]) == pytest.approx(1.0)
    assert volatility(portfolio_returns(prices, pd.Series({"USDC": 1.0}))) == pytest.approx(0.0)
