import pandas as pd


def avg_daily_value(prices: pd.DataFrame, volumes: pd.DataFrame,
                    window: int = 30) -> pd.Series:
    """Average daily traded value in USD per ticker over the last `window` trading sessions.
    Stocks and ETFs: price x share volume. Crypto (-USD): Yahoo already reports
    volume in dollars, so it is used as is. Aligns volume to prices.index to
    prevent calendar-day distortion and look-ahead bias."""
    out = {}
    for t in prices.columns:
        if t not in volumes.columns:
            continue
        # Align volume to the price index (trading sessions) to ensure temporal consistency
        vol = volumes[t].reindex(prices.index)
        # Compute traded value: crypto is already in USD, stocks are price * volume
        traded = vol if t.endswith("-USD") else (prices[t] * vol)
        # Average the last 'window' sessions that have valid data
        series = traded.dropna()
        if not series.empty:
            out[t] = float(series.tail(window).mean())
    return pd.Series(out, dtype=float)


def days_to_exit(position_values: pd.Series, adv: pd.Series,
                 participation: float = 0.10) -> pd.Series:
    """Days needed to sell each position at `participation` of average daily volume."""
    adv = adv.reindex(position_values.index).replace(0, float("nan"))
    return position_values / (participation * adv)