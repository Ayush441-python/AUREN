"""o1 Exchange Integration: Public o1 Alpha Token API (networkId=8453) & Deterministic Risk-to-Rebalance Router."""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

import requests

from engine.wallet import (
    KNOWN_BASE_TOKENS,
    encode_erc8021_suffix,
    load_bundled_tokens,
    underlying_ticker,
)

logger = logging.getLogger("auren-o1-exchange")

O1_ALPHA_API_URL = "https://api.o1.exchange/api/v1/alpha-tokens"
O1_TRADING_ORDER_URL = "https://api.o1.exchange/api/v2/order"
O1_TRADING_COMPLETE_URL = "https://api.o1.exchange/api/v2/order/complete"
O1_TERMINAL_BASE_URL = "https://o1.exchange"
BASE_NETWORK_ID = 8453
USDC_BASE_ADDRESS = "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913"


def _build_contract_catalog() -> Dict[str, Dict[str, Any]]:
    """Map lowercase Base Mainnet contract addresses and tickers to verified token metadata."""
    by_addr: Dict[str, Dict[str, Any]] = {}
    for t in load_bundled_tokens() + KNOWN_BASE_TOKENS:
        addr = str(t.get("contract_address", "")).lower()
        if addr.startswith("0x") and len(addr) == 42:
            symbol = t.get("symbol", "?")
            ticker = t.get("ticker") or underlying_ticker(symbol)
            by_addr[addr] = {
                "contract_address": addr,
                "symbol": symbol,
                "ticker": ticker,
                "name": t.get("name", symbol),
                "decimals": int(t.get("decimals", 8 if addr.startswith("0xb20") else 18)),
                "is_b20_stock": addr.startswith("0xb20"),
                "isin": t.get("isin"),
            }
    return by_addr


def _build_ticker_catalog() -> Dict[str, Dict[str, Any]]:
    """Map AUREN tickers (e.g. NVDA, ETH-USD, AERO-USD, USDC) to Base Mainnet contract metadata."""
    by_ticker: Dict[str, Dict[str, Any]] = {}
    for meta in _build_contract_catalog().values():
        tk = meta["ticker"]
        # Prefer B20 or primary representation
        if tk not in by_ticker or meta["is_b20_stock"]:
            by_ticker[tk] = meta
    return by_ticker


def fetch_o1_alpha_tokens(network_id: int = BASE_NETWORK_ID, timeout: int = 4) -> Dict[str, Any]:
    """Fetch ranked o1 Alpha token contract addresses from GET https://api.o1.exchange/api/v1/alpha-tokens?networkId=8453
    with deterministic fallback to verified Base Mainnet B20 & DeFi contracts."""
    if not isinstance(network_id, int) or isinstance(network_id, bool) or network_id <= 0:
        raise ValueError("networkId must be a positive integer")

    catalog = _build_contract_catalog()
    raw_addresses: List[str] = []
    source = "live_o1_api"

    try:
        r = requests.get(
            O1_ALPHA_API_URL,
            params={"networkId": network_id},
            timeout=timeout,
        )
        if r.status_code == 200:
            data = r.json()
            if isinstance(data, list):
                raw_addresses = [str(a).lower() for a in data if isinstance(a, str)]
    except Exception as e:
        logger.info(f"o1 Alpha Token API unreachable ({e}); using verified Base 8453 registry fallback.")

    if not raw_addresses:
        source = "verified_base_8453_fallback"
        raw_addresses = list(catalog.keys())

    # Deduplicate preserving first ranked occurrence (per o1 Alpha spec)
    seen = set()
    ranked_addresses: List[str] = []
    for addr in raw_addresses:
        if addr not in seen:
            seen.add(addr)
            ranked_addresses.append(addr)

    # Also ensure our verified B20 & Base ecosystem contracts are represented in the enriched view
    for addr in catalog:
        if addr not in seen:
            seen.add(addr)
            ranked_addresses.append(addr)

    enriched: List[Dict[str, Any]] = []
    for idx, addr in enumerate(ranked_addresses[:100], start=1):
        meta = catalog.get(addr)
        enriched.append(
            {
                "alpha_rank": idx,
                "contract_address": addr,
                "symbol": meta["symbol"] if meta else f"TOKEN_{addr[:6]}",
                "ticker": meta["ticker"] if meta else None,
                "name": meta["name"] if meta else "Base Alpha Asset",
                "decimals": meta["decimals"] if meta else 18,
                "is_b20_stock": meta["is_b20_stock"] if meta else addr.startswith("0xb20"),
                "auren_supported": meta is not None,
                "o1_terminal_url": f"{O1_TERMINAL_BASE_URL}/?networkId={network_id}&token={addr}",
            }
        )

    return {
        "network_id": network_id,
        "network_name": "Base Mainnet" if network_id == 8453 else f"Chain {network_id}",
        "endpoint": f"{O1_ALPHA_API_URL}?networkId={network_id}",
        "source": source,
        "count": len(enriched),
        "addresses": [item["contract_address"] for item in enriched],
        "tokens": enriched,
    }


def compute_optimal_rebalance_weights(current_weights: Dict[str, float]) -> Dict[str, float]:
    """Deterministically rebalance portfolio weights to eliminate AUREN concentration & HHI penalties:
    - Caps single-asset top weight at <= 25% (below 30% penalty rule)
    - Ensures >= 4.5 effective assets (1/HHI >= 4, eliminating <4 effective assets rule)
    - Adds uncorrelated Base B20 / stable diversifiers (USDC, AAPL, MSFT, GLD) to reduce sector concentration <50% & volatility
    """
    total = sum(v for v in current_weights.values() if v > 0)
    if total <= 0:
        return {"NVDA": 0.25, "AAPL": 0.25, "MSFT": 0.20, "ETH-USD": 0.15, "USDC": 0.15}

    norm = {k: v / total for k, v in current_weights.items() if v > 0}

    # Diversifier pool across distinct risk groups (Equities, Gold, Stablecoin, Crypto)
    diversifiers = ["USDC", "GLD", "AAPL", "MSFT", "BTC-USD"]
    target: Dict[str, float] = dict(norm)

    # Ensure at least 5 distinct assets so 1/HHI >= 4.2
    for d_tk in diversifiers:
        if len(target) >= 5:
            break
        if d_tk not in target:
            target[d_tk] = 0.0

    # Guarantee a minimum 15% defensive anchor (USDC) if volatility/concentration was high
    if "USDC" not in target or target.get("USDC", 0.0) < 0.14:
        needed = 0.15 - target.get("USDC", 0.0)
        target["USDC"] = 0.15
        other_keys = [k for k in target if k != "USDC" and target[k] > 0.05]
        if other_keys:
            for k in other_keys:
                target[k] = max(0.05, target[k] - needed / len(other_keys))

    # Cap the top weight and redistribute proportionally, with no weight ever dropped.
    #
    # The documented guarantees are "top weight <= 25%" and "effective assets (1/HHI) >= 4.5".
    # With 5 holdings those two cannot both hold at a 0.24 cap: four assets at 0.24 force the fifth
    # down to 0.04, and 1/HHI = 4.31. Two defects came from the old fill loop, which clamped each
    # recipient at 0.24 and silently discarded the overflow:
    #   * the weights then summed to < 1.0, so the closing `v / s` renormalisation scaled the capped
    #     assets straight back up (0.24 -> 0.3333) and filtered the zero-weight diversifiers out, i.e.
    #     a 100%-NVDA book came back as 33.3/33.3/33.3 with 3.0 effective assets;
    #   * even without that, filling only USDC/GLD first left a 0.04 stub (4.31 effective assets).
    # This is the standard capped proportional allocation: freeze every asset above the cap, spread the
    # remaining budget across the rest in proportion to their requested weights, repeat. The cap is
    # 0.22 so the worst case (4 assets at the cap, one at the remainder) is 1/HHI = 4.81 >= 4.5, and it
    # is raised to 1/n if there are fewer than 5 holdings (where 1/n already satisfies both bounds).
    n_assets = len(target)
    cap = max(0.22, 1.0 / n_assets) if n_assets else 0.22
    frozen = {k for k, w in target.items() if w >= cap - 1e-12}
    weights = {k: (cap if k in frozen else w) for k, w in target.items()}
    for _ in range(16):
        free = [k for k in weights if k not in frozen]
        if not free:
            break
        budget = 1.0 - cap * len(frozen)
        free_sum = sum(max(target[k], 0.0) for k in free)
        if free_sum <= 1e-12:
            share = budget / len(free)
            for k in free:
                weights[k] = share
            frozen.update(free)
            break
        over = [k for k in free if max(target[k], 0.0) * (budget / free_sum) > cap + 1e-12]
        if not over:
            for k in free:
                weights[k] = max(target[k], 0.0) * (budget / free_sum)
            break
        for k in over:
            weights[k] = cap
            frozen.add(k)
    target = weights

    # Normalise to 1.0, drop the zero-weight diversifier placeholders, then round so that the published
    # weights still sum to exactly 1.0 (rounding each of 8 legs to 4 dp and dropping anything <= 0.005
    # lost up to 1.5% of the budget, which the old code never gave back).
    s = sum(v for v in target.values() if v > 0)
    if s <= 0:
        return {"NVDA": 0.25, "AAPL": 0.25, "MSFT": 0.20, "ETH-USD": 0.15, "USDC": 0.15}
    exact = {k: v / s for k, v in target.items() if v / s > 1e-9}
    rounded = {k: round(v, 4) for k, v in exact.items()}
    drift = round(1.0 - sum(rounded.values()), 4)
    if drift:
        k = max(exact, key=lambda a: exact[a])
        rounded[k] = round(rounded[k] + drift, 4)
    return {k: v for k, v in rounded.items() if v > 0}


def build_o1_rebalance_plan(
    before_risk: Dict[str, Any],
    after_risk: Dict[str, Any],
    portfolio_value: float = 100000.0,
    builder_code: str = "bc_auren",
) -> Dict[str, Any]:
    """Build deterministic Risk-to-Rebalance trade legs, o1 Alpha rank lookup, and o1 Trading API (/api/v2/order) payload."""
    before_w: Dict[str, float] = before_risk.get("normalized_weights", {})
    after_w: Dict[str, float] = after_risk.get("normalized_weights", {})
    ticker_catalog = _build_ticker_catalog()
    alpha_info = fetch_o1_alpha_tokens(BASE_NETWORK_ID)
    alpha_rank_by_addr = {
        t["contract_address"].lower(): t["alpha_rank"] for t in alpha_info.get("tokens", [])
    }

    all_tickers = sorted(set(before_w.keys()) | set(after_w.keys()))
    trades: List[Dict[str, Any]] = []
    orders: List[Dict[str, Any]] = []

    erc8021_suffix = encode_erc8021_suffix(builder_code)

    for tk in all_tickers:
        w_old = float(before_w.get(tk, 0.0))
        w_new = float(after_w.get(tk, 0.0))
        delta = round(w_new - w_old, 4)
        if abs(delta) < 0.005:
            continue

        action = "BUY" if delta > 0 else "SELL"
        usd_amount = round(abs(delta) * portfolio_value, 2)
        meta = ticker_catalog.get(tk)
        contract_addr = (
            meta["contract_address"]
            if meta
            else "0x4200000000000000000000000000000000000006"
        )
        symbol = meta["symbol"] if meta else tk
        decimals = meta["decimals"] if meta else 18
        alpha_rank = alpha_rank_by_addr.get(contract_addr.lower())

        token_in = USDC_BASE_ADDRESS if action == "BUY" else contract_addr
        token_out = contract_addr if action == "BUY" else USDC_BASE_ADDRESS

        o1_terminal_url = (
            f"{O1_TERMINAL_BASE_URL}/?networkId={BASE_NETWORK_ID}"
            f"&inputCurrency={token_in}&outputCurrency={token_out}"
        )

        order_payload = {
            "endpoint": O1_TRADING_ORDER_URL,
            "completionEndpoint": O1_TRADING_COMPLETE_URL,
            "networkId": BASE_NETWORK_ID,
            "side": action,
            "tokenIn": token_in,
            "tokenOut": token_out,
            "symbol": symbol,
            "ticker": tk,
            "amountUsd": usd_amount,
            "decimals": decimals,
            "mevProtection": True,
            "permit2": True,
            "autoSlippage": True,
            "maxSlippageBps": 50,
            "erc8021BuilderCode": builder_code.strip(),
            "erc8021DataSuffix": f"0x{erc8021_suffix}" if erc8021_suffix else None,
        }
        orders.append(order_payload)

        trades.append(
            {
                "action": action,
                "ticker": tk,
                "symbol": symbol,
                "contract_address": contract_addr,
                "decimals": decimals,
                "is_b20_stock": contract_addr.startswith("0xb20"),
                "o1_alpha_rank": alpha_rank,
                "current_weight": round(w_old, 4),
                "target_weight": round(w_new, 4),
                "delta_weight": delta,
                "trade_usd": usd_amount,
                "o1_terminal_url": o1_terminal_url,
                "o1_order_payload": order_payload,
            }
        )

    # Sort SELL trims first, then BUY rotations by dollar size
    trades.sort(key=lambda x: (0 if x["action"] == "SELL" else 1, -x["trade_usd"]))

    return {
        "network_id": BASE_NETWORK_ID,
        "portfolio_value": portfolio_value,
        "before": {
            "score": before_risk["score"],
            "level": before_risk["level"],
            "volatility": before_risk["volatility"],
            "max_drawdown": before_risk["max_drawdown"],
            "effective_assets": before_risk["concentration"]["effective_assets"],
            "top_asset": before_risk["concentration"]["top_asset"],
            "top_weight": before_risk["concentration"]["top_weight"],
            "reasons": before_risk.get("reasons", []),
        },
        "after": {
            "score": after_risk["score"],
            "level": after_risk["level"],
            "volatility": after_risk["volatility"],
            "max_drawdown": after_risk["max_drawdown"],
            "effective_assets": after_risk["concentration"]["effective_assets"],
            "top_asset": after_risk["concentration"]["top_asset"],
            "top_weight": after_risk["concentration"]["top_weight"],
            "reasons": after_risk.get("reasons", []),
        },
        "score_reduction": max(0, int(before_risk["score"]) - int(after_risk["score"])),
        "target_weights": after_w,
        "trades": trades,
        "o1_order_bundle": {
            "baseUrl": "https://api.o1.exchange",
            "orderEndpoint": O1_TRADING_ORDER_URL,
            "completeEndpoint": O1_TRADING_COMPLETE_URL,
            "networkId": BASE_NETWORK_ID,
            "mevProtection": True,
            "permit2": True,
            "orders": orders,
        },
    }

