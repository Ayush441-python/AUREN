import pandas as pd

from backend.app.services.analytics import compute_portfolio_liquidity
from engine import data


def test_missing_volume_is_unavailable(monkeypatch):
    cache = pd.read_csv(data.VOL_CACHE, index_col=0, parse_dates=True)
    assert "AERO-USD" not in cache.columns
    dates = cache.index[-30:]
    prices = pd.DataFrame({"AERO-USD": 1.25, "BTC-USD": 70_000}, index=dates)
    volumes = pd.DataFrame({"AERO-USD": 850_000, "BTC-USD": 100_000_000}, index=dates)

    def run(provider_volumes):
        monkeypatch.setattr(data, "_memo", {})

        def download(field, tickers, period):
            return (prices if field == "Close" else provider_volumes).copy()

        monkeypatch.setattr(data, "_download", download)
        return compute_portfolio_liquidity(
            portfolio_value=1_700_000,
            weights={"AERO-USD": 50, "BTC-USD": 50},
            adv_participation=0.10,
        )

    complete = run(volumes)
    missing = run(volumes[["BTC-USD"]])
    assert complete["assets"][0]["days_to_exit"] == 10.0
    assert missing["assets"][1] == complete["assets"][1]
    assert missing["assets"][0]["adv"] is None
    assert missing["assets"][0]["days_to_exit"] is None
    assert complete["max_days_to_exit_complete"] is True
    assert missing["max_days_to_exit_complete"] is False
