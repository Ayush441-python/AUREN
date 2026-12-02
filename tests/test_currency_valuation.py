"""Offline regressions for #226 and #273: portfolio values are in USD."""
from types import SimpleNamespace

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from engine import data
from engine.universe import GROUPS, SECTORS


@pytest.fixture
def market(monkeypatch):
    dates = pd.bdate_range("2025-01-06", periods=40)
    closes = pd.DataFrame({"MSFT": 100.0, "7203.T": 10000.0,
                           "JPY=X": 100.0}, index=dates)
    currencies = {"MSFT": "USD", "7203.T": "JPY"}
    for symbol in ("7203.T", "TEST.L"):
        monkeypatch.setitem(SECTORS, symbol, "Fixture equities")
        monkeypatch.setitem(GROUPS, symbol, "Equities")
    monkeypatch.setattr(data, "_memo", {})

    def download(tickers, **kwargs):
        frame = closes.reindex(columns=tickers)
        return {"Close": frame, "Volume": frame * 0 + 12000.0}

    monkeypatch.setattr(data, "yf", SimpleNamespace(
        download=download,
        Ticker=lambda ticker: SimpleNamespace(info={"currency": currencies.get(ticker)}),
    ))
    return closes, currencies


@pytest.mark.parametrize("ending_fx, ending_price, expected", [
    (120.0, 12000.0, 100.0),
    (80.0, 8000.0, 100.0),
    (100.0, 12000.0, 110.0),
])
def test_risk_values_native_prices_in_usd(market, ending_fx, ending_price, expected):
    closes, _ = market
    closes.loc[closes.index[20:], "7203.T"] = ending_price
    closes.loc[closes.index[20:], "JPY=X"] = ending_fx
    response = TestClient(app).post("/risk", json={"weights": {"MSFT": 50, "7203.T": 50}})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["price_series"]["Portfolio"][-1] == pytest.approx(expected)
    if expected == 100.0:
        assert result["volatility"] == 0.0
        assert result["max_drawdown"] == 0.0


def test_liquidity_is_invariant_to_quote_currency(market):
    closes, _ = market
    closes["7203.T"] = 1000.0
    closes["JPY=X"] = 150.0
    closes["MSFT"] = 1000.0 / 150.0
    client = TestClient(app)
    results = []
    for symbol in ("7203.T", "MSFT"):
        response = client.post("/liquidity", json={
            "weights": {symbol: 100}, "portfolio_value": 240000,
            "adv_participation": 0.1,
        })
        assert response.status_code == 200, response.text
        results.append(response.json()["assets"][0])
    assert [row["adv"] for row in results] == [80000.0, 80000.0]
    assert [row["days_to_exit"] for row in results] == [30.0, 30.0]


@pytest.mark.parametrize("endpoint", ["/risk", "/liquidity"])
@pytest.mark.parametrize("bad_rate", [None, 0.0, -1.0, float("inf")])
def test_missing_or_invalid_fx_fails_explicitly(market, endpoint, bad_rate):
    closes, _ = market
    closes["JPY=X"] = float("nan") if bad_rate is None else bad_rate
    response = TestClient(app).post(endpoint, json={
        "weights": {"7203.T": 100}, "portfolio_value": 240000,
    })
    assert response.status_code == 502, response.text
    assert "USD" in response.json()["detail"]


def test_expired_fx_cannot_be_filled_as_usd_history(market):
    closes, _ = market
    closes.loc[closes.index[24:], "JPY=X"] = float("nan")
    response = TestClient(app).post("/risk", json={"weights": {"7203.T": 100}})
    assert response.status_code == 502, response.text


@pytest.mark.parametrize("ending_fx, expected", [(120.0, 91.67), (80.0, 112.5)])
def test_fx_move_changes_usd_value_of_flat_local_asset(market, ending_fx, expected):
    closes, _ = market
    closes.loc[closes.index[20:], "JPY=X"] = ending_fx
    response = TestClient(app).post("/risk", json={"weights": {"MSFT": 50, "7203.T": 50}})
    assert response.status_code == 200, response.text
    assert response.json()["price_series"]["Portfolio"][-1] == pytest.approx(expected)


def test_future_fx_does_not_value_an_earlier_observation(market):
    closes, _ = market
    closes.loc[closes.index[0], "JPY=X"] = float("nan")
    response = TestClient(app).post("/risk", json={"weights": {"7203.T": 100}})
    assert response.status_code == 502, response.text


def test_invalid_observed_fx_is_not_replaced_by_yesterdays_rate(market):
    closes, _ = market
    closes.loc[closes.index[20], "JPY=X"] = 0.0
    response = TestClient(app).post("/risk", json={"weights": {"7203.T": 100}})
    assert response.status_code == 502, response.text


def test_stock_closure_carries_local_close_but_uses_fresh_fx(market):
    closes, _ = market
    closes.loc[closes.index[20], "7203.T"] = float("nan")
    closes.loc[closes.index[20:], "JPY=X"] = 120.0
    response = TestClient(app).post("/risk", json={"weights": {"MSFT": 50, "7203.T": 50}})
    assert response.status_code == 200, response.text
    assert response.json()["price_series"]["Portfolio"][20] == 91.67


def test_unknown_quote_currency_fails_explicitly(market):
    _, currencies = market
    currencies["7203.T"] = None
    response = TestClient(app).post("/risk", json={"weights": {"7203.T": 100}})
    assert response.status_code == 502, response.text


@pytest.mark.parametrize("currency, local_price", [("GBp", 10000.0), ("GBP", 100.0)])
def test_pence_and_pounds_have_the_same_usd_liquidity(market, currency, local_price):
    closes, currencies = market
    closes["TEST.L"] = local_price
    closes["GBP=X"] = 0.8  # 0.8 pounds per USD: both shares are worth USD 125.
    currencies["TEST.L"] = currency
    response = TestClient(app).post("/liquidity", json={
        "weights": {"TEST.L": 100}, "portfolio_value": 300000,
        "adv_participation": 0.1,
    })
    assert response.status_code == 200, response.text
    row = response.json()["assets"][0]
    assert row["adv"] == 1500000.0
    assert row["days_to_exit"] == 2.0
