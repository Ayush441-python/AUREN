import pytest
from fastapi.testclient import TestClient
from backend.app.main import app
from engine import wallet


@pytest.mark.parametrize("native, wrapped", [(0.0004, 0), (0, 0.0004), (0.0002, 0.0002)])
def test_eth_allocation(monkeypatch, native, wrapped):
    tokens = {t["symbol"]: t for t in wallet.KNOWN_BASE_TOKENS}
    balances = {tokens["USDC"]["contract_address"]: 1.0}
    if wrapped:
        balances[tokens["WETH"]["contract_address"]] = wrapped
    monkeypatch.setattr(wallet, "list_tokenized_stocks", lambda: [])
    monkeypatch.setattr(wallet, "token_balances", lambda *a, **k: balances)
    monkeypatch.setattr(wallet, "get_native_eth_balance", lambda *a: native)
    monkeypatch.setattr(wallet, "get_latest_prices", lambda tickers: ({"ETH-USD": 2500.0, "USDC": 1.0}, None))
    response = TestClient(app).post("/wallet", json={"address": "0x" + "11" * 20})
    assert response.status_code == 200
    result = response.json()
    assert result["total_value"] == 2.0
    assert result["portfolio"] == {"ETH-USD": 0.5, "USDC": 0.5}
