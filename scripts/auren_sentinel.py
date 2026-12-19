#!/usr/bin/env python3
"""AUREN Risk Sentinel — external agent demo for the AUREN API Integration Bounty.

Zero-dependency Python 3 client that consumes the live AUREN production API
(https://auren-api-8yrq.onrender.com) end to end:

  1. GET  /healthz        — service health gate (retries through cold starts)
  2. GET  /universe       — validate watchlist tickers against the live universe
  3. POST /risk           — score each watchlist portfolio, keep the top risk hit
  4. POST /liquidity      — model a full exit at a capped ADV participation rate
  5. POST /attest/encode  — encode an ERC-8021 attestation of the worst portfolio

It then applies a simple alerting policy (score >= 70 or any single hit
>= 20 points) and writes a machine-readable JSON report plus a human
summary. Run it on a schedule (cron / GitHub Actions) to act as a
standing risk sentinel for a book of portfolios.

Usage: python3 auren_sentinel.py [--out report.json] [--value 2500000]
"""
import argparse
import json
import sys
import time
import urllib.error
import urllib.request

API = "https://auren-api-8yrq.onrender.com"

WATCHLIST = {
    "Balanced 60/40": {"SPY": 0.60, "TLT": 0.40},
    "AI Momentum": {"NVDA": 0.40, "MSFT": 0.30, "GOOGL": 0.15, "AMZN": 0.15},
    "Defensive Income": {"JNJ": 0.30, "PG": 0.25, "KO": 0.25, "WMT": 0.20},
    "Crypto Beta": {"BTC-USD": 0.60, "ETH-USD": 0.40},
}


def call(method, path, payload=None, retries=4):
    """JSON request with backoff — Render free-tier cold starts can take ~30s."""
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(
                API + path, method=method,
                data=json.dumps(payload).encode() if payload is not None else None,
                headers={"content-type": "application/json", "user-agent": "auren-sentinel/1.0"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except (urllib.error.URLError, TimeoutError) as e:
            last = e
            time.sleep(3 * (attempt + 1))
    raise SystemExit(f"AUREN API unreachable at {path}: {last}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="auren_report.json")
    ap.add_argument("--value", type=float, default=2_500_000, help="portfolio value for exit model")
    ap.add_argument("--adv", type=float, default=0.10, help="max ADV participation (0-1)")
    args = ap.parse_args()

    health = call("GET", "/healthz")
    assert health.get("status") == "healthy", health
    universe = call("GET", "/universe")
    known = set(universe.get("sectors", {})) | set(universe.get("assets", []))

    results, alerts = [], []
    for name, weights in WATCHLIST.items():
        unknown = [t for t in weights if known and t not in known and "-" not in t]
        risk = call("POST", "/risk", {"weights": weights})
        liq = call("POST", "/liquidity", {
            "weights": weights, "portfolio_value": args.value,
            "adv_participation": args.adv})
        top_hit = max(risk.get("hits", [[0, ""]]), key=lambda h: h[0])
        row = {
            "portfolio": name, "weights": weights, "unknown_tickers": unknown,
            "score": risk["score"], "level": risk["level"],
            "reasons": risk.get("reasons", []), "top_hit_points": top_hit[0],
            "top_hit": top_hit[1], "max_days_to_exit": liq.get("max_days_to_exit"),
        }
        results.append(row)
        if row["score"] >= 70 or top_hit[0] >= 20:
            alerts.append(f"{name}: score {row['score']} ({row['level']}) — {top_hit[1]}")
        print(f"{name:18} score={row['score']:>3} {row['level']:6} "
              f"exit<={row['max_days_to_exit']}d  top hit: {top_hit[1]}")

    worst = max(results, key=lambda r: r["score"])
    top_asset = max(worst["weights"], key=worst["weights"].get)
    attest = call("POST", "/attest/encode", {
        "score": worst["score"], "level": worst["level"], "top_asset": top_asset})
    print(f"\nWorst portfolio: {worst['portfolio']} (score {worst['score']})")
    print(f"ERC-8021 attestation calldata: {str(attest)[:160]}")

    report = {"api": API, "health": health, "results": results,
              "alerts": alerts, "worst_portfolio": worst["portfolio"],
              "attestation": attest}
    with open(args.out, "w") as f:
        json.dump(report, f, indent=2)
    print(f"\nAlerts: {len(alerts)}")
    for a in alerts:
        print("  !", a)
    print(f"Report written to {args.out}")
    return 1 if alerts else 0


if __name__ == "__main__":
    sys.exit(main())
