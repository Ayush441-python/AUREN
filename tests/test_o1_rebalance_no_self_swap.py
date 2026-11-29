import pytest
from fastapi.testclient import TestClient
from backend.app.main import app

client = TestClient(app)


def test_rebalance_does_not_emit_usdc_self_swap_on_concentrated_portfolio():
    """Regression test for Issue #450:
    Verifies that introducing USDC into an optimal rebalance allocation does not emit
    an invalid USDC -> USDC self-swap DEX trade leg or order payload.
    """
    res = client.post(
        "/rebalance",
        json={
            "weights": {"NVDA": 70, "ETH-USD": 30},
            "portfolio_value": 100000.0,
            "builder_code": "bc_c4zqoeov",
        },
    )
    assert res.status_code == 200
    plan = res.json()

    # Target weights must still retain USDC for risk modeling
    assert "USDC" in plan.get("target_weights", {})
    assert plan["target_weights"]["USDC"] > 0

    orders = plan.get("o1_order_bundle", {}).get("orders", [])
    trades = plan.get("trades", [])

    assert len(orders) == len(trades)
    assert len(orders) > 0

    # Ensure zero self-swaps or USDC order legs
    for o in orders:
        assert o["ticker"].upper() != "USDC", f"Found invalid USDC order: {o}"
        assert o["tokenIn"].lower() != o["tokenOut"].lower(), f"Self-swap order detected: {o}"

    for t in trades:
        assert t["ticker"].upper() != "USDC", f"Found invalid USDC trade leg: {t}"


def test_rebalance_does_not_emit_usdc_self_swap_on_overweight_usdc_portfolio():
    """Regression test for Issue #450:
    Verifies that trimming an overweight USDC portfolio does not emit an invalid
    SELL USDC -> USDC order.
    """
    res = client.post(
        "/rebalance",
        json={
            "weights": {"USDC": 80, "NVDA": 20},
            "portfolio_value": 100000.0,
            "builder_code": "bc_c4zqoeov",
        },
    )
    assert res.status_code == 200
    plan = res.json()

    assert "USDC" in plan.get("target_weights", {})

    orders = plan.get("o1_order_bundle", {}).get("orders", [])
    trades = plan.get("trades", [])

    assert len(orders) == len(trades)
    assert len(orders) > 0

    for o in orders:
        assert o["ticker"].upper() != "USDC", f"Found invalid USDC order: {o}"
        assert o["tokenIn"].lower() != o["tokenOut"].lower(), f"Self-swap order detected: {o}"

    for t in trades:
        assert t["ticker"].upper() != "USDC", f"Found invalid USDC trade leg: {t}"
