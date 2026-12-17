import numpy as np
import pandas as pd

from engine.universe import GROUPS, SECTORS, _GROUP_MEMBERS

# Hypothetical shocks, not forecasts. Keys can be a ticker, an industry or a group.
SCENARIOS = {
    "Big Tech falls 20%": {"Big Tech": -0.20},
    "Chip selloff (semis fall 25%)": {"Semiconductors": -0.25,
                                      "Semiconductor Equipment": -0.25,
                                      "Memory Chips": -0.25},
    "NVDA falls 15%": {"NVDA": -0.15},
    "Crypto crash 40%": {"Crypto": -0.40},
    "Broad selloff": {
        "Big Tech": -0.15, "AI & Semiconductors": -0.20,
        "Software & Cybersecurity": -0.15, "Internet & Communication": -0.10,
        "Consumer & Retail": -0.10, "Healthcare & Biotechnology": -0.08,
        "Industrial & Energy": -0.08, "Financials": -0.10,
        "Crypto": -0.30, "Gold": 0.03,
        "Bonds & Fixed Income": 0.02, "Gold & Commodities": 0.03,
        "Cash & Stablecoins": 0.0,
    },
}

# Startup assertion: every group-keyed (comprehensive) scenario must cover all
# groups defined in engine/universe.py::_GROUP_MEMBERS, so a newly added group
# can never silently fall through to 0.0 via shock_for().
_ALL_GROUPS = set(_GROUP_MEMBERS)
for _scenario_name, _shocks in SCENARIOS.items():
    # A scenario is "group-keyed" when all of its keys are group names.
    if _shocks and all(k in _ALL_GROUPS for k in _shocks) and len(_shocks) >= 3:
        _missing = _ALL_GROUPS - set(_shocks)
        assert not _missing, (
            f"Scenario {_scenario_name!r} is missing group shocks: "
            f"{sorted(_missing)}"
        )


def shock_for(ticker: str, shocks: dict) -> float:
    """Ticker shock beats industry shock, which beats group shock."""
    for key in (ticker, SECTORS.get(ticker), GROUPS.get(ticker)):
        if key in shocks:
            return shocks[key]
    return 0.0


def stress(w: pd.Series, shocks: dict) -> float:
    return float(sum(wt * shock_for(t, shocks) for t, wt in w.items()))


def worst_periods(pr: pd.Series) -> dict:
    month = (1 + pr).rolling(21).apply(np.prod, raw=True) - 1
    return {"worst_day": float(pr.min()), "worst_month": float(month.min())}