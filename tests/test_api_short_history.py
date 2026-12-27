"""Test risk against the current 30-day alignment rule, without a feed."""
import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.app.api.endpoints.analytics import router
from backend.app.services import analytics


def risk(monkeypatch, values):
    prices = pd.DataFrame(
        {"NVDA": values}, index=pd.date_range("2026-03-01", periods=len(values))
    )
    monkeypatch.setattr(analytics, "_get_load_prices_fn", lambda: lambda *a, **k: prices)
    app = FastAPI()
    app.include_router(router)
    return TestClient(app).post("/risk", json={"weights": {"NVDA": 1}})


def test_too_short_still_uses_the_overlap_rule(monkeypatch):
    result = risk(monkeypatch, [100.0, 110.0])
    assert result.status_code == 422
    assert "overlapping" in result.json()["detail"]


@pytest.mark.parametrize("bad", [0.0, float("inf")])
def test_bad_price_inside_a_full_history_is_rejected(monkeypatch, bad):
    result = risk(monkeypatch, [101.0] * 15 + [bad] + [104.0] * 15)
    assert result.status_code == 422
    assert "non-zero" in result.json()["detail"]


def test_overflowing_return_is_not_zero_risk(monkeypatch):
    result = risk(monkeypatch, [1e-250, 1e250] + [101.0] * 28)
    assert result.status_code == 422
    assert "finite daily portfolio returns" in result.json()["detail"]


def test_valid_thirty_day_history(monkeypatch):
    result = risk(monkeypatch, list(range(100, 130)))
    assert result.status_code == 200
    assert result.json()["volatility"] > 0
