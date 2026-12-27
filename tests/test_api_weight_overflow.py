"""Normalize even when the sum of the raw positive floats would overflow."""
import pytest
from fastapi import HTTPException

from backend.app.services.analytics import normalize_and_validate_weights
from engine.metrics import concentration


def test_weight_sum_overflow_is_still_an_equal_portfolio():
    w = normalize_and_validate_weights({"NVDA": 1e308, "MSFT": 1e308})
    assert w.to_dict() == pytest.approx({"NVDA": 0.5, "MSFT": 0.5})
    assert concentration(w)["effective_assets"] == pytest.approx(2.0)


def test_alias_sums_cannot_overflow_before_scaling():
    w = normalize_and_validate_weights({"NVDA": 1e308, " nvda ": 1e308, "MSFT": 1e308})
    assert w.to_dict() == pytest.approx({"NVDA": 2 / 3, "MSFT": 1 / 3})


@pytest.mark.parametrize("scale", [1e-310, 1.0, 8e307])
def test_proportions_are_invariant_to_scale(scale):
    w = normalize_and_validate_weights({"NVDA": scale, "MSFT": 2 * scale})
    assert w.to_dict() == pytest.approx({"NVDA": 1 / 3, "MSFT": 2 / 3})


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf"), 0.0, -1.0])
def test_invalid_values_cannot_hide_behind_an_alias(bad):
    with pytest.raises(HTTPException) as exc:
        normalize_and_validate_weights({"NVDA": 2.0, "nvda": bad})
    assert exc.value.status_code == 400
