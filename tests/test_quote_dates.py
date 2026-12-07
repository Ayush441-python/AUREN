from unittest.mock import patch
import pandas as pd
import pytest
from engine import data, wallet


def test_get_latest_prices_returns_ticker_specific_observation_dates():
    """
    Resolves #503:
    When requesting a ticker with a blank final observation in the CSV (e.g. AAPL on 2026-11-17),
    get_latest_prices must return the date of that ticker's own last valid observation (2026-11-16),
    rather than forward-filling the final dataframe index date across all tickers.
    """
    prices_aapl, ts_aapl = data.get_latest_prices(["AAPL"])
    assert prices_aapl.get("AAPL") == pytest.approx(352.78)
    assert ts_aapl[:10] == "2026-11-16"

    prices_eth, ts_eth = data.get_latest_prices(["ETH-USD"])
    assert prices_eth.get("ETH-USD") is not None
    assert ts_eth[:10] == "2026-11-17"

    prices_both, ts_both = data.get_latest_prices(["AAPL", "ETH-USD"])
    assert hasattr(ts_both, "get")
    assert ts_both.get("AAPL")[:10] == "2026-11-16"
    assert ts_both.get("ETH-USD")[:10] == "2026-11-17"


def test_wallet_holdings_distinct_observation_dates_unmodified_fixture():
    """
    Resolves #503:
    Wallet holdings for AAPL and native ETH must report their respective
    last valid observation dates (2026-11-16 vs 2026-11-17).
    """
    token = {"symbol": "AAPLc", "ticker": "AAPL", "contract_address": "0x" + "1" * 40}
    with (
        patch.object(wallet, "list_tokenized_stocks", return_value=[token]),
        patch.object(wallet, "token_balances", return_value={token["contract_address"]: 1}),
        patch.object(wallet, "get_native_eth_balance", return_value=1),
    ):
        rows = wallet.wallet_holdings("0x" + "2" * 40, {"AAPL", "ETH-USD"})["rows"]

    holding_dates = {r["ticker"]: r["nav_updated"][:10] for r in rows}
    assert holding_dates["AAPL"] == "2026-11-16"
    assert holding_dates["ETH-USD"] == "2026-11-17"
    assert holding_dates["AAPL"] != holding_dates["ETH-USD"]
