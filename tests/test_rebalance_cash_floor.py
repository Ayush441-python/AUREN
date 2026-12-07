import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.app import main
from engine import o1_exchange


@pytest.mark.parametrize(
    ("cash", "expected"),
    [(0.139, 0.15), (0.14, 0.15), (0.145, 0.15), (0.15, 0.15), (0.16, 0.16)],
)
def test_rebalance_returns_the_cash_target(monkeypatch, cash, expected):
    stocks = ["AAPL", "AMZN", "GOOGL", "MSFT"]
    weights = {stock: (1 - cash) / len(stocks) for stock in stocks}
    weights["USDC"] = cash
    dates = pd.bdate_range("2026-01-05", periods=40)
    prices = pd.DataFrame({stock: range(100, 140) for stock in stocks}, index=dates)
    prices["USDC"] = 1.0
    monkeypatch.setattr(main, "load_prices", lambda tickers, period: prices[tickers])
    monkeypatch.setattr(o1_exchange, "fetch_o1_alpha_tokens", lambda network_id: {"tokens": []})

    with TestClient(main.app) as client:
        response = client.post("/rebalance", json={"weights": weights, "portfolio_value": 100_000})

    assert response.status_code == 200, response.text
    target = response.json()["target_weights"]
    assert target["USDC"] == pytest.approx(expected)
    for stock in stocks:
        assert target[stock] == pytest.approx((1 - expected) / len(stocks))


def test_cash_floor_when_each_stock_is_below_five_percent():
    stocks = "AAPL MSFT AMZN GOOGL META NVDA AMD INTC QCOM ORCL PYPL COST WMT SBUX PEP PG DIS JPM V MA".split()
    weights = {stock: 0.0495 for stock in stocks}
    weights["USDC"] = 0.01

    target = o1_exchange.compute_optimal_rebalance_weights(weights)

    assert target["USDC"] == pytest.approx(0.15)
    assert all(target[stock] == pytest.approx(0.0425) for stock in stocks)
    assert sum(target.values()) == pytest.approx(1)
