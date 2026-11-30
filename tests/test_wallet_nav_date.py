from unittest.mock import patch
import pandas as pd
from engine import data, wallet


def test_wallet_uses_last_valid_quote_date_per_ticker():
    idx = pd.to_datetime(["2026-11-16", "2026-11-17"])
    mock_df = pd.DataFrame(
        {
            "AAPL": [352.78, float("nan")],
            "ETH-USD": [1800.0, 1828.0699],
        },
        index=idx,
    )
    token = {"symbol": "AAPLc", "ticker": "AAPL", "contract_address": "0x" + "1" * 40}

    with (
        patch.object(data, "_cached", return_value=mock_df),
        patch.object(wallet, "list_tokenized_stocks", return_value=[token]),
        patch.object(wallet, "token_balances", return_value={token["contract_address"]: 1.0}),
        patch.object(wallet, "get_native_eth_balance", return_value=1.0),
    ):
        res = wallet.wallet_holdings("0x" + "2" * 40, {"AAPL", "ETH-USD"})

    by_ticker = {r["ticker"]: r for r in res["rows"]}
    assert by_ticker["AAPL"]["price"] == 352.78
    assert by_ticker["AAPL"]["nav_updated"] == "2026-11-16T21:00:00Z"
    assert by_ticker["ETH-USD"]["price"] == 1828.0699
    assert by_ticker["ETH-USD"]["nav_updated"] == "2026-11-17T21:00:00Z"
