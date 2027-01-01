from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import pandas as pd

from engine import data, wallet

SESSIONS = {
    "2025-11-28": "18:00:00Z",  # day after Thanksgiving, 13:00 ET
    "2026-01-15": "21:00:00Z",  # winter, 16:00 EST
    "2026-07-15": "20:00:00Z",  # summer, 16:00 EDT
}


def test_equity_quote_uses_the_session_close_time():
    quotes = pd.read_csv(data.CACHE, index_col="Date")
    asset = {"symbol": "JPMc", "ticker": "JPM", "contract_address": "0x" + "1" * 40}
    with TemporaryDirectory() as directory:
        csv = Path(directory) / "market.csv"
        for day, close in SESSIONS.items():
            quotes.loc[[day], ["JPM"]].to_csv(csv)
            with (
                patch.object(data, "CACHE", csv),
                patch.object(wallet, "list_tokenized_stocks", return_value=[asset]),
                patch.object(wallet, "token_balances", return_value={asset["contract_address"]: 1}),
                patch.object(wallet, "get_native_eth_balance", return_value=0),
            ):
                row = wallet.wallet_holdings("0x" + "2" * 40, {"JPM"})["rows"][0]
            assert row["price"] == round(quotes.loc[day, "JPM"], 4)
            assert row["nav_updated"] == f"{day}T{close}", day
