"""Regression tests ensuring POST /rebalance never emits USDC -> USDC self-swap orders."""
from fastapi.testclient import TestClient

from backend.app.main import app
from engine.o1_exchange import (
    USDC_BASE_ADDRESS,
    build_o1_rebalance_plan,
)

client = TestClient(app)


def _assert_no_self_swaps(plan: dict) -> None:
    trades = plan["trades"]
    orders = plan["o1_order_bundle"]["orders"]
    assert len(orders) == len(trades)
    for trade in trades:
        assert trade["ticker"].upper() != "USDC"
        payload = trade["o1_order_payload"]
        assert payload["tokenIn"].lower() != payload["tokenOut"].lower()
        assert f"inputCurrency={USDC_BASE_ADDRESS}&outputCurrency={USDC_BASE_ADDRESS}" not in trade["o1_terminal_url"].lower()
    for order in orders:
        assert order["ticker"].upper() != "USDC"
        assert order["tokenIn"].lower() != order["tokenOut"].lower()


def test_rebalance_plan_keeps_usdc_target_without_buy_self_swap():
    before_risk = {
        "score": 82,
        "level": "High",
        "volatility": 35.0,
        "max_drawdown": -25.0,
        "normalized_weights": {"NVDA": 0.70, "ETH-USD": 0.30},
        "concentration": {"effective_assets": 1.72, "top_asset": "NVDA", "top_weight": 0.70},
        "reasons": [],
    }
    after_risk = {
        "score": 38,
        "level": "Low",
        "volatility": 18.0,
        "max_drawdown": -12.0,
        "normalized_weights": {"NVDA": 0.24, "ETH-USD": 0.24, "USDC": 0.15, "GLD": 0.19, "AAPL": 0.18},
        "concentration": {"effective_assets": 4.8, "top_asset": "NVDA", "top_weight": 0.24},
        "reasons": [],
    }

    plan = build_o1_rebalance_plan(before_risk, after_risk, portfolio_value=100000.0, builder_code="bc_c4zqoeov")
    assert plan["target_weights"]["USDC"] >= 0.14
    assert len(plan["trades"]) >= 2
    _assert_no_self_swaps(plan)


def test_rebalance_plan_skips_sell_self_swap_when_trimming_excess_usdc():
    before_risk = {
        "score": 65,
        "level": "High",
        "volatility": 10.0,
        "max_drawdown": -5.0,
        "normalized_weights": {"USDC": 0.80, "NVDA": 0.20},
        "concentration": {"effective_assets": 1.47, "top_asset": "USDC", "top_weight": 0.80},
        "reasons": [],
    }
    after_risk = {
        "score": 35,
        "level": "Low",
        "volatility": 15.0,
        "max_drawdown": -10.0,
        "normalized_weights": {"USDC": 0.24, "NVDA": 0.24, "GLD": 0.20, "AAPL": 0.16, "MSFT": 0.16},
        "concentration": {"effective_assets": 4.85, "top_asset": "USDC", "top_weight": 0.24},
        "reasons": [],
    }

    plan = build_o1_rebalance_plan(before_risk, after_risk, portfolio_value=50000.0, builder_code="bc_c4zqoeov")
    assert plan["target_weights"]["USDC"] == 0.24
    _assert_no_self_swaps(plan)
    assert all(
        o["tokenIn"].lower() == USDC_BASE_ADDRESS
        for o in plan["o1_order_bundle"]["orders"]
        if o["side"] == "BUY"
    )


def test_post_rebalance_endpoint_never_emits_self_swap():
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
    assert plan["after"]["score"] < plan["before"]["score"]
    assert plan["target_weights"]["USDC"] >= 0.14
    assert len(plan["trades"]) >= 2
    _assert_no_self_swaps(plan)
