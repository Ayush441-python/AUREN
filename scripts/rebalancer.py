#!/usr/bin/env python3
"""
AUREN What-If Rebalancer (Zero-Dependency Python 3 CLI)
Calls POST https://auren-api-8yrq.onrender.com/risk for a base portfolio
plus three deterministic what-if variants:
  1. cap30: Cap every holding at 30% and redistribute pro-rata (iterated)
  2. equal: Equal-weight all holdings
  3. drop-top: Drop the largest holding and rescale remaining weights

Ranks all four by AUREN risk score, volatility, and max drawdown.
Includes retry logic for Render cold starts.
"""

import sys
import json
import urllib.request
import urllib.error
import time

API_URL = "https://auren-api-8yrq.onrender.com/risk"
DEFAULT_WEIGHTS = {"NVDA": 40.0, "MSFT": 30.0, "GOOGL": 15.0, "ETH-USD": 15.0}
DEFAULT_PERIOD = "2y"


def call_auren_api(weights: dict, period: str = DEFAULT_PERIOD, retries: int = 5, backoff: int = 5) -> dict:
    payload = json.dumps({"weights": weights, "period": period}).encode("utf-8")
    req = urllib.request.Request(
        API_URL,
        data=payload,
        headers={"Content-Type": "application/json", "User-Agent": "AurenRebalancer/1.0"}
    )
    
    for attempt in range(1, retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=30) as response:
                if response.status == 200:
                    return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", errors="ignore")
            print(f"[!] HTTP Error {e.code}: {body}", file=sys.stderr)
            if e.status < 500:
                sys.exit(1)
        except Exception as e:
            print(f"[~] Attempt {attempt}/{retries} failed (Render cold start?): {e}", file=sys.stderr)
            
        if attempt < retries:
            print(f"[~] Retrying in {backoff}s...", file=sys.stderr)
            time.sleep(backoff)
            backoff *= 2
            
    print(f"[-] Error: Could not reach AUREN API at {API_URL} after {retries} attempts.", file=sys.stderr)
    sys.exit(1)


def compute_cap30(weights: dict) -> dict:
    w = {k: float(v) for k, v in weights.items()}
    total = sum(w.values())
    w = {k: v / total for k, v in w.items()}
    
    for _ in range(10):
        excess = 0.0
        capped = {}
        uncapped_keys = []
        for k, val in w.items():
            if val > 0.30:
                excess += val - 0.30
                capped[k] = 0.30
            else:
                uncapped_keys.append(k)
        if excess <= 0 or not uncapped_keys:
            break
        uncapped_total = sum(w[k] for k in uncapped_keys)
        new_w = dict(capped)
        for k in uncapped_keys:
            if uncapped_total > 0:
                new_w[k] = w[k] + excess * (w[k] / uncapped_total)
            else:
                new_w[k] = 0.30
        w = new_w
        
    return {k: round(v * 100, 2) for k, v in w.items()}


def compute_equal(weights: dict) -> dict:
    keys = list(weights.keys())
    n = len(keys)
    if n == 0:
        return {}
    share = round(100.0 / n, 2)
    return {k: share for k in keys}


def compute_drop_top(weights: dict) -> dict:
    if not weights:
        return {}
    top_key = max(weights, key=weights.get)
    remaining = {k: v for k, v in weights.items() if k != top_key}
    if not remaining:
        return {top_key: 100.0}
    total = sum(remaining.values())
    return {k: round((v / total) * 100.0, 2) for k, v in remaining.items()}


def main():
    print(f"=== AUREN What-If Rebalancer ===")
    print(f"Base Portfolio: {DEFAULT_WEIGHTS} (Period: {DEFAULT_PERIOD})")
    
    variants = {
        "base": DEFAULT_WEIGHTS,
        "cap30": compute_cap30(DEFAULT_WEIGHTS),
        "equal": compute_equal(DEFAULT_WEIGHTS),
        "drop-top": compute_drop_top(DEFAULT_WEIGHTS),
    }
    
    results = []
    for name, w in variants.items():
        print(f"[*] Querying API for variant '{name}' with weights {w}...")
        data = call_auren_api(w, DEFAULT_PERIOD)
        results.append({
            "variant": name,
            "score": data.get("score"),
            "level": data.get("level"),
            "volatility": data.get("volatility"),
            "max_drawdown": data.get("max_drawdown"),
            "weights": w
        })
        
    # Sort by risk score ascending (Lower is better/lower risk)
    results.sort(key=lambda x: x.get("score", float('inf')))
    
    print("\n" + "=" * 65)
    print(f"{'VARIANT':<10} | {'SCORE':<8} | {'VOLATILITY':<12} | {'MAX DRAWDOWN':<12} | {'WEIGHTS'}")
    print("-" * 65)
    for r in results:
        vol_pct = f"{r['volatility'] * 100:.1f}%" if isinstance(r['volatility'], (int, float)) else "N/A"
        mdd_pct = f"{r['max_drawdown'] * 100:.1f}%" if isinstance(r['max_drawdown'], (int, float)) else "N/A"
        score_lvl = f"{r['score']} {r['level']}"
        weights_str = ", ".join([f"{k}:{v}%" for k, v in r['weights'].items()])
        print(f"{r['variant']:<10} | {score_lvl:<8} | {vol_pct:<12} | {mdd_pct:<12} | {weights_str}")
    print("=" * 65)
    print("Analytics only, not investment advice. Past data does not predict the future.")
    
    if len(sys.argv) > 1 and sys.argv[1] == "--json":
        print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
