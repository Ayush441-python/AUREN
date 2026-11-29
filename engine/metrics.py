import numpy as np
import pandas as pd
from engine.universe import GROUPS


def sector_exposure(w: pd.Series) -> pd.Series:
    """Weight per broad group (Big Tech, Crypto, ...)."""
    return w.groupby(w.index.map(lambda t: GROUPS.get(t, "Other"))).sum().sort_values(ascending=False)


def concentration(w: pd.Series) -> dict:
    hhi = float((w ** 2).sum())  # 1.0 = everything in one asset
    return {
        "top_asset": w.idxmax(),
        "top_weight": float(w.max()),
        "top3_weight": float(w.nlargest(3).sum()),
        "hhi": hhi,
        "effective_assets": 1 / hhi,  # "you really own this many assets"
    }


def portfolio_returns(prices: pd.DataFrame, w: pd.Series) -> pd.Series:
    r = prices[w.index].dropna().pct_change().dropna()
    return r @ w  # assumes weights held constant each day


def volatility(pr: pd.Series) -> float:
    return float(pr.std() * np.sqrt(252))  # annualised


def return_shape(pr: pd.Series) -> dict:
    """Adjusted sample skewness and Fisher excess kurtosis by trading horizon."""
    result = {}
    for window in (1, 10, 21):
        sample = pr if window == 1 else (1 + pr).rolling(window).apply(np.prod, raw=True) - 1
        sample = sample.replace([np.inf, -np.inf], np.nan).dropna()
        spread = sample.max() - sample.min()
        skewness = kurtosis = None
        if len(sample) >= 3 and spread > 0:
            scaled = (sample - sample.min()) / spread
            skewness = float(scaled.skew())
            if len(sample) >= 4:
                kurtosis = float(scaled.kurt())
        result[str(window)] = {"skewness": skewness, "excess_kurtosis": kurtosis}
    return result


def max_drawdown(pr: pd.Series) -> float:
    value = (1 + pr).cumprod()
    return float((value / value.cummax() - 1).min())


def correlation(prices: pd.DataFrame, tickers) -> pd.DataFrame:
    return prices[list(tickers)].dropna().pct_change().dropna().corr()


def high_pairs(corr: pd.DataFrame, threshold: float = 0.7) -> list[tuple]:
    cols = list(corr.columns)
    return [(a, b, round(float(corr.loc[a, b]), 2))
            for i, a in enumerate(cols) for b in cols[i + 1:]
            if corr.loc[a, b] > threshold]