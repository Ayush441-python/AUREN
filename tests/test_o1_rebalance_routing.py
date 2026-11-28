"""Order-routing guarantees for POST /rebalance (see issue #427).

A rebalance plan is only useful if each emitted leg names the asset it claims to trade.
Two ways that used to break, both asserted here against the pure plan builder:

  * a ticker with no Base contract was silently routed to the WETH fallback, so a plan
    that said "BUY GLD" produced an order for WETH;
  * the mandatory USDC anchor produced a USDC-for-USDC order (tokenIn == tokenOut).

These tests import engine.o1_exchange directly, so they run without the web app and
without network access: the o1 Alpha lookup is stubbed out.
"""

import pytest

from engine import o1_exchange


WETH = "0x4200000000000000000000000000000000000006"
USDC = "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913"


def _risk(score, weights, top_asset="NVDA"):
    return {
        "score": score,
        "level": "Low",
        "volatility": 0.2,
        "max_drawdown": -0.15,
        "concentration": {
            "effective_assets": 2.0,
            "top_asset": top_asset,
            "top_weight": max(weights.values()),
        },
        "reasons": [],
        "normalized_weights": weights,
    }


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    """Keep the plan deterministic: the o1 Alpha lookup must not reach the network."""
    monkeypatch.setattr(
        o1_exchange,
        "fetch_o1_alpha_tokens",
        lambda *a, **k: {"tokens": [], "source": "test"},
    )


def _plan(before, after, value=100_000.0):
    return o1_exchange.build_o1_rebalance_plan(before, after, value)


def test_registry_missing_ticker_is_not_routed_to_weth():
    """GLD/SLV are in /universe but not in the bundled contract registry."""
    before = _risk(85, {"GLD": 0.6, "SLV": 0.4}, top_asset="GLD")
    after = _risk(20, {"GLD": 0.25, "SLV": 0.25, "USDC": 0.5}, top_asset="GLD")
    plan = _plan(before, after)

    assert plan["trades"] == [], "a ticker without a verified contract must not become an order"
    assert plan["o1_order_bundle"]["orders"] == []
    reasons = {u["ticker"]: u["reason"] for u in plan["unroutable"]}
    assert reasons["GLD"] == "no_base_contract"
    assert reasons["SLV"] == "no_base_contract"
    assert plan["plan_complete"] is False


def test_no_leg_payload_ever_names_the_fallback_or_swaps_a_token_for_itself():
    """Regression guard over every leg the builder can emit for a routable portfolio."""
    before = _risk(85, {"NVDA": 0.7, "ETH-USD": 0.3})
    target = o1_exchange.compute_optimal_rebalance_weights(before["normalized_weights"])
    plan = _plan(before, _risk(20, target))

    for leg in plan["trades"]:
        payload = leg["o1_order_payload"]
        assert leg["contract_address"] != WETH or leg["symbol"] == "WETH"
        assert payload["tokenIn"] != payload["tokenOut"], f"{leg['ticker']} swaps a token for itself"
        assert payload["ticker"] == leg["ticker"]

    assert [u["ticker"] for u in plan["unroutable"] if u["reason"] == "cash_leg"] == ["USDC"]
    # The optimizer's own target includes GLD, which has no Base contract, so this plan is
    # honestly reported as incomplete rather than silently shopping for WETH.
    assert {u["ticker"] for u in plan["unroutable"] if u["reason"] == "no_base_contract"} == {"GLD"}
    assert plan["plan_complete"] is False


def test_usdc_change_is_reported_as_cash_not_as_a_swap():
    before = _risk(50, {"USDC": 0.1, "NVDA": 0.9})
    after = _risk(20, {"USDC": 0.4, "NVDA": 0.6})
    plan = _plan(before, after)

    assert "USDC" not in [leg["ticker"] for leg in plan["trades"]]
    cash = [u for u in plan["unroutable"] if u["reason"] == "cash_leg"]
    assert len(cash) == 1
    assert cash[0]["ticker"] == "USDC"
    assert cash[0]["trade_usd"] == pytest.approx(30_000.0)
    assert all(o["tokenIn"] != USDC or o["tokenOut"] != USDC for o in plan["o1_order_bundle"]["orders"])


def test_routable_legs_still_carry_the_right_contract_and_builder_code():
    """The fix must not disable routing for tickers that do have a contract."""
    before = _risk(85, {"NVDA": 1.0})
    after = _risk(20, {"NVDA": 0.25, "AAPL": 0.25, "MSFT": 0.2, "USDC": 0.3})
    plan = o1_exchange.build_o1_rebalance_plan(before, after, 100_000.0, "bc_c4zqoeov")

    traded = {leg["ticker"]: leg for leg in plan["trades"]}
    assert set(traded) == {"NVDA", "AAPL", "MSFT"}
    for leg in plan["trades"]:
        payload = leg["o1_order_payload"]
        assert leg["contract_address"].startswith("0xb20"), "expected a tokenized-stock contract"
        # BUY settles into the asset, SELL settles out of it: either way the asset contract
        # is named on the side that moves it, and USDC is the other side.
        if payload["side"] == "BUY":
            assert payload["tokenOut"] == leg["contract_address"]
            assert payload["tokenIn"] == USDC
        else:
            assert payload["tokenIn"] == leg["contract_address"]
            assert payload["tokenOut"] == USDC
        assert payload["decimals"] == leg["decimals"] == 8
    sell = traded["NVDA"]["o1_order_payload"]
    assert sell["side"] == "SELL" and sell["tokenOut"] == USDC
    assert plan["o1_order_bundle"]["orders"][0]["erc8021BuilderCode"] == "bc_c4zqoeov"
    assert len(plan["o1_order_bundle"]["orders"]) == len(plan["trades"])
    assert plan["plan_complete"] is True
