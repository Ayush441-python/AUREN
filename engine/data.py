import math
import pathlib
import threading
import time
from typing import NamedTuple

import pandas as pd

try:
    import yfinance as yf
except ImportError:
    yf = None

ROOT = pathlib.Path(__file__).parent.parent / "data"
CACHE = ROOT / "prices.csv"
VOL_CACHE = ROOT / "volume.csv"

# In-memory cache so /risk, /liquidity and the what-if tab do not each hit
# Yahoo Finance again for the same tickers (slow, and Yahoo rate-limits).
TTL_SECONDS = 3600
_memo: dict = {}
_lock = threading.Lock()


def _download(field: str, tickers: list[str], period: str) -> pd.DataFrame | None:
    if yf is None:
        return None
    try:
        df = yf.download(tickers, period=period, auto_adjust=True,
                         progress=False)[field]
        if isinstance(df, pd.Series):
            df = df.to_frame(tickers[0])
        # Drop empty rows AND tickers Yahoo returned nothing for.
        df = df.dropna(how="all").dropna(axis=1, how="all")
        if not df.empty:
            return df
    except Exception:
        pass
    return None


# Reference terminal prices & proxy bases for Base ecosystem assets when Yahoo is offline
_SYNTHETIC_PROXIES: dict[str, tuple[str, float, float]] = {
    "AERO-USD": ("ETH-USD", 1.45, 1.35),
    "VIRTUAL-USD": ("ETH-USD", 2.85, 1.45),
    "SOL-USD": ("ETH-USD", 215.0, 1.20),
    "AVAX-USD": ("ETH-USD", 34.0, 1.25),
    "DOGE-USD": ("BTC-USD", 0.38, 1.40),
    "LINK-USD": ("ETH-USD", 18.5, 1.15),
    "SUI-USD": ("ETH-USD", 3.25, 1.35),
    "COIN": ("BTC-USD", 310.0, 1.25),
    "MSTR": ("BTC-USD", 385.0, 1.40),
    "SPY": ("MSFT", 595.0, 0.55),
    "QQQ": ("NVDA", 515.0, 0.65),
}


def _cached_with_sources(path: pathlib.Path, tickers: list[str]) -> tuple[pd.DataFrame, set[str]]:
    try:
        cached = pd.read_csv(path, index_col=0, parse_dates=True)
    except FileNotFoundError:
        return pd.DataFrame(), set()

    observed = set(cached.columns)
    is_vol = path == VOL_CACHE
    for t in tickers:
        if t in cached.columns:
            continue
        if t in {"USDC", "USDT", "DAI"}:
            cached[t] = 5_000_000_000.0 if is_vol else 1.0
        elif t in _SYNTHETIC_PROXIES:
            base_col, target_price, beta = _SYNTHETIC_PROXIES[t]
            if is_vol:
                cached[t] = 85_000_000.0 if t.endswith("-USD") else 12_000_000.0
            elif base_col in cached.columns:
                base_series = cached[base_col].ffill().bfill()
                rets = base_series.pct_change().fillna(0.0) * beta
                synth = (1.0 + rets.clip(lower=-0.45, upper=0.45)).cumprod()
                last_val = float(synth.iloc[-1]) if len(synth) > 0 else 1.0
                cached[t] = (synth / (last_val if last_val > 0 else 1.0)) * target_price

    selected = [t for t in tickers if t in cached.columns]
    return cached[selected], set(selected) - observed


def _cached(path: pathlib.Path, tickers: list[str]) -> pd.DataFrame:
    frame, _ = _cached_with_sources(path, tickers)
    return frame


class CachedQuote(NamedTuple):
    price: float
    as_of: str
    estimated: bool


def _close_timestamp(day) -> str:
    return f"{day:%Y-%m-%d}T21:00:00Z" if hasattr(day, "strftime") else str(day)


def get_latest_quotes(tickers: list[str]) -> tuple[dict[str, CachedQuote], str | None]:
    """Return each ticker's last quote and its origin, plus the cache snapshot date."""
    if not tickers:
        return {}, None
    df, estimates = _cached_with_sources(CACHE, list(dict.fromkeys(tickers)))
    if df.empty:
        return {}, None
    quotes = {}
    for ticker, series in df.items():
        values = series.dropna()
        if values.empty:
            continue
        price = float(values.iloc[-1])
        if math.isfinite(price) and price > 0:
            quotes[ticker] = CachedQuote(
                price, _close_timestamp(values.index[-1]), ticker in estimates
            )
    return quotes, _close_timestamp(df.index[-1])


def get_latest_prices(tickers: list[str]) -> tuple[dict[str, float], str | None]:
    """Return latest prices rounded to four decimals and the cache snapshot timestamp."""
    quotes, snapshot = get_latest_quotes(tickers)
    return {t: round(q.price, 4) for t, q in quotes.items()}, snapshot


def _load(field: str, tickers: list[str], period: str,
          cache_path: pathlib.Path) -> pd.DataFrame:
    tickers = list(dict.fromkeys(tickers))
    key = (field, tuple(sorted(tickers)), period)
    now = time.time()
    with _lock:
        hit = _memo.get(key)
        if hit and now - hit[0] < TTL_SECONDS:
            return hit[1].copy()

    df = _download(field, tickers, period)
    if df is None:
        df = _cached(cache_path, tickers)
    else:
        # Yahoo skipped some tickers: backfill them from the bundled CSV cache.
        missing = [t for t in tickers if t not in df.columns]
        if missing:
            fill = _cached(cache_path, missing)
            if not fill.empty:
                try:
                    df = df.join(fill, how="left")
                except Exception:
                    pass

    df = df[[t for t in tickers if t in df.columns]]
    if not df.empty:
        with _lock:
            _memo[key] = (now, df)
    return df.copy()


def load_prices(tickers: list[str], period: str = "2y") -> pd.DataFrame:
    return _load("Close", tickers, period, CACHE)


def load_volumes(tickers: list[str], period: str = "2y") -> pd.DataFrame:
    return _load("Volume", tickers, period, VOL_CACHE)
