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


def max_drawdown(pr: pd.Series) -> float:
    value = (1 + pr).cumprod()
    return float((value / value.cummax() - 1).min())


def correlation(prices: pd.DataFrame, tickers) -> pd.DataFrame:
    """Pearson correlation of daily returns.

    A constant series (a dollar-pegged stablecoin, a halted ticker) has zero variance, so its
    returns are all 0.0 and pandas returns NaN for its whole row/column -- including the diagonal,
    because the correlation of a variable with itself is 0/0 in that case. The mathematical
    invariant Corr(X, X) = 1.0 still holds by definition, so the diagonal is restored here: a
    caller that fills the remaining NaN with 0.0 then gets the correct "undefined correlation"
    off-diagonal without losing the diagonal's meaning. The returned frame is symmetric and every
    diagonal entry is exactly 1.0.
    """
    corr = prices[list(tickers)].dropna().pct_change().dropna().corr()
    for t in corr.columns:
        corr.loc[t, t] = 1.0
    # Zero-variance rows come back entirely NaN; make the matrix symmetric so a caller filling NaN
    # with 0.0 cannot produce an asymmetric matrix (NaN vs 0.0 in the mirrored cell).
    corr = corr.fillna(corr.T)
    for t in corr.columns:
        corr.loc[t, t] = 1.0
    return corr


def high_pairs(corr: pd.DataFrame, threshold: float = 0.7) -> list[tuple]:
    cols = list(corr.columns)
    return [(a, b, round(float(corr.loc[a, b]), 2))
            for i, a in enumerate(cols) for b in cols[i + 1:]
            if corr.loc[a, b] > threshold]