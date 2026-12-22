import json

import pytest

from engine.report import unverified_numbers


@pytest.mark.parametrize("token", ["9" * 309, "9" * 400, "9" * 309 + ".25"])
def test_out_of_range_report_number_is_flagged_and_json_safe(token):
    result = unverified_numbers(f"Portfolio value: ${token}.", {"value": 2500})
    assert result == [token]
    assert json.loads(json.dumps(result, allow_nan=False)) == [token]


def test_grouped_out_of_range_number_keeps_original_text():
    token = ",".join(["999"] * 103)
    assert unverified_numbers(token, {}) == [token]


def test_out_of_range_metric_does_not_verify_report_number():
    token = "9" * 309
    assert unverified_numbers(token, {"value": token}) == [token]


def test_representable_large_number_stays_numeric():
    token = "1" + "0" * 308
    assert unverified_numbers(token, {}) == [1e308]
    assert unverified_numbers(token, {"value": token}) == []


def test_existing_number_and_percentage_matching():
    assert unverified_numbers("Value $2,500; volatility 25%.", {"value": 2500, "vol": .25}) == []
    assert unverified_numbers("Value $2,700.", {"value": 2500}) == [2700.0]


def test_report_service_returns_overflow_warning_without_error(monkeypatch):
    from backend.app.services import analytics

    token = "9" * 309
    monkeypatch.setattr(analytics, "ai_report", lambda *args, **kwargs: f"Value ${token}.")
    result = analytics.generate_report_narrative({"value": 2500}, "test", "unused", "test")
    assert result["unverified_numbers"] == [token]
    json.dumps(result, allow_nan=False)
