"""Regression tests for AUREN#486: price provenance must be dated, NAV beats a stale proxy."""
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
import engine.wallet as wallet


def _token(nav_price, nav_as_of, symbol="MSTRc", addr="0xb2000000000000000000004884b426556b92883d"):
    return {
        "symbol": symbol,
        "contract_address": addr,
        "decimals": 8,
        "multiplier": 1,
        "nav_price": nav_price,
        "nav_price_updated_at": nav_as_of,
    }


def _wallet_body(rows, balances):
    usdc = next(t for t in wallet.KNOWN_BASE_TOKENS if t["symbol"] == "USDC")
    with (
        patch.object(wallet, "list_tokenized_stocks", return_value=rows),
        patch.object(wallet, "token_balances", return_value=balances),
        patch.object(wallet, "get_native_eth_balance", return_value=0.0),
    ):
        return TestClient(app).post("/wallet", json={"address": "0x" + "1" * 40}).json()


def test_select_price_prefers_newer_nav_over_stale_proxy():
    token = _token(81.54, "2026-11-27T20:02:02Z")
    price, as_of, source = wallet.select_price(
        "MSTR", token, {"MSTR": 385.0}, "2026-11-17T21:00:00Z"
    )
    assert (price, as_of, source) == (81.54, "2026-11-27T20:02:02Z", "catalog_nav")


def test_select_price_keeps_newer_market_quote():
    token = _token(81.54, "2026-11-17T21:00:00Z")
    price, as_of, source = wallet.select_price(
        "MSTR", token, {"MSTR": 385.0}, "2026-11-27T21:00:00Z"
    )
    assert (price, as_of, source) == (385.0, "2026-11-27T21:00:00Z", "market_cache")


def test_select_price_falls_back_when_only_one_source_exists():
    token = _token(81.54, "2026-11-27T20:02:02Z")
    assert wallet.select_price("MSTR", token, {}, None) == (81.54, "2026-11-27T20:02:02Z", "catalog_nav")
    assert wallet.select_price("MSTR", {}, {"MSTR": 385.0}, "2026-11-17T21:00:00Z") == (
        385.0, "2026-11-17T21:00:00Z", "market_cache",
    )
    assert wallet.select_price("MSTR", {}, {}, None) == (0.0, None, "missing")


def test_wallet_uses_nav_total_and_weights():
    """End-to-end: one MSTRc at an $81.54 NAV plus 200 USDC is $281.54, not $585.00."""
    token = _token(81.54, "2026-11-27T20:02:02Z")
    usdc = next(t for t in wallet.KNOWN_BASE_TOKENS if t["symbol"] == "USDC")
    body = _wallet_body([token], {token["contract_address"]: 1.0, usdc["contract_address"]: 200.0})

    holding = next(row for row in body["holdings"] if row["token"] == "MSTRc")
    assert holding["price"] == 81.54
    assert holding["price_source"] == "catalog_nav"
    assert holding["nav_updated"] == "2026-11-27T20:02:02Z"
    assert body["total_value"] == pytest.approx(281.54)
    assert body["portfolio"]["MSTR"] == pytest.approx(0.289621, abs=1e-6)
    assert body["portfolio"]["USDC"] == pytest.approx(0.710379, abs=1e-6)


def test_wallet_still_uses_market_quote_when_nav_is_missing():
    token = _token(None, None)
    usdc = next(t for t in wallet.KNOWN_BASE_TOKENS if t["symbol"] == "USDC")
    body = _wallet_body([token], {token["contract_address"]: 1.0, usdc["contract_address"]: 200.0})

    holding = next(row for row in body["holdings"] if row["token"] == "MSTRc")
    assert holding["price"] == 385.0
    assert holding["price_source"] == "market_cache"
