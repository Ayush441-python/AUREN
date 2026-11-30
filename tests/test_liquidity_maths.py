import pytest
import pandas as pd
from fastapi.testclient import TestClient
from backend.app.main import app

client = TestClient(app)


def test_liquidity_valid_positive_adv():
    """Verify that normally liquid assets compute valid non-null max_days_to_exit."""
    response = client.post(
        "/liquidity",
        json={
            "portfolio_value": 100_000_000,
            "weights": {"NVDA": 60, "MSFT": 40},
            "adv_participation": 0.01,
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert "assets" in data
    assert len(data["assets"]) == 2
    assert data["max_days_to_exit"] is not None
    assert data["max_days_to_exit"] >= 0.0
    assert data.get("untradable_holdings_present") is False


def test_liquidity_untradable_asset_returns_none_and_flags_untradable(monkeypatch):
    """
    Mathematical Proof:
    When a portfolio holds an untradable asset (ADV = 0), its liquidation time
    diverges to infinity: T_i = V_i / (p * ADV_i) -> +inf.
    The portfolio exit horizon is max(T_i) = +inf.
    It must NOT report 0.0 or be masked by surviving assets, but return max_days_to_exit=None
    and untradable_holdings_present=True.
    """
    idx = pd.date_range("2026-01-01", periods=10, freq="D")

    def mock_prices(tickers, period="30d"):
        return pd.DataFrame({"NVDA": [100.0] * 10, "UNTRADED": [50.0] * 10}, index=idx)

    def mock_volumes(tickers, period="30d"):
        return pd.DataFrame({"NVDA": [1_000_000.0] * 10, "UNTRADED": [0.0] * 10}, index=idx)

    monkeypatch.setattr("backend.app.main.load_prices", mock_prices)
    monkeypatch.setattr("backend.app.main.load_volumes", mock_volumes)

    response = client.post(
        "/liquidity",
        json={
            "portfolio_value": 100000,
            "weights": {"NVDA": 80, "UNTRADED": 20},
            "adv_participation": 0.1,
        },
    )
    assert response.status_code == 200
    data = response.json()

    # NVDA has volume, UNTRADED has 0 ADV / non-finite days
    assets = {a["ticker"]: a for a in data["assets"]}
    assert assets["NVDA"]["days_to_exit"] is not None
    assert assets["UNTRADED"]["days_to_exit"] is None
    assert assets["UNTRADED"]["adv"] in [0.0, None]

    # Bottleneck is infinite; must not report NVDA's exit time or default to 0.0
    assert data["max_days_to_exit"] is None
    assert data["untradable_holdings_present"] is True


def test_liquidity_all_zero_adv_does_not_report_zero_days(monkeypatch):
    """
    A single-asset or multi-asset portfolio with zero volume must NOT report
    max_days_to_exit = 0.0 (instantaneous liquidity).
    """
    idx = pd.date_range("2026-01-01", periods=10, freq="D")

    def mock_prices(tickers, period="30d"):
        return pd.DataFrame({"ILLIQUID": [10.0] * 10}, index=idx)

    def mock_volumes(tickers, period="30d"):
        return pd.DataFrame({"ILLIQUID": [0.0] * 10}, index=idx)

    monkeypatch.setattr("backend.app.main.load_prices", mock_prices)
    monkeypatch.setattr("backend.app.main.load_volumes", mock_volumes)

    response = client.post(
        "/liquidity",
        json={
            "portfolio_value": 50000,
            "weights": {"ILLIQUID": 100},
            "adv_participation": 0.1,
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["max_days_to_exit"] is None
    assert data["untradable_holdings_present"] is True
