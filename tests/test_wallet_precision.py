"""Wallet valuation must retain token precision until USD rounding."""

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
import engine.wallet as wallet


@pytest.mark.parametrize("satoshis,usd", [(40, 0.04), (160, 0.16), (500, 0.50)])
def test_wallet_preserves_equal_btc_usdc_allocations(monkeypatch, satoshis, usd):
    # Exercise the real holdings calculation and endpoint without RPC or prices API.
    tokens = {t["symbol"]: t for t in wallet.KNOWN_BASE_TOKENS}
    btc_amount = satoshis / 10**tokens["cbBTC"]["decimals"]
    balances = {
        tokens["cbBTC"]["contract_address"]: btc_amount,
        tokens["USDC"]["contract_address"]: usd,
    }
    monkeypatch.setattr(wallet, "list_tokenized_stocks", lambda: [])
    monkeypatch.setattr(wallet, "token_balances", lambda *a, **kw: balances)
    monkeypatch.setattr(wallet, "get_native_eth_balance", lambda *a: 0.0)
    monkeypatch.setattr(
        wallet, "get_latest_prices",
        lambda tickers: ({"BTC-USD": 100_000.0, "USDC": 1.0}, None),
    )

    response = TestClient(app).post("/wallet", json={"address": "0x" + "a" * 40})
    assert response.status_code == 200
    data = response.json()
    holdings = {row["token"]: row for row in data["holdings"]}
    assert holdings["cbBTC"]["value"] == pytest.approx(usd)
    assert holdings["USDC"]["value"] == pytest.approx(usd)
    assert data["total_value"] == pytest.approx(2 * usd)
    assert data["portfolio"] == {"BTC-USD": 0.5, "USDC": 0.5}
    assert data["skipped_count"] == 0
    assert holdings["cbBTC"]["tokens"] == pytest.approx(btc_amount, abs=1e-12)
    assert holdings["cbBTC"]["shares"] == pytest.approx(btc_amount, abs=1e-12)
