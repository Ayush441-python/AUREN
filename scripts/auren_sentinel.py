#!/usr/bin/env python3
"""AUREN Risk Sentinel - standing risk monitor for a book of portfolios.

Zero-dependency Python 3 client for the live AUREN API:

  1. GET  /healthz       - health gate (retries through Render cold starts)
  2. GET  /universe      - validates every watchlist ticker
  3. POST /risk          - scores each portfolio, keeps its largest hit
  4. POST /liquidity     - models a full exit at a capped ADV participation
  5. POST /attest/encode - ERC-8021 attestation for the worst portfolio

Alert policy: flag any portfolio whose score is >= 70 or which has a single
hit >= 20 points. Exit codes: 0 = no alerts, 1 = alerts fired, 2 = API or
usage error. That makes it drop straight into cron or a GitHub Actions job.

Usage:
    python3 auren_sentinel.py [--out report.json] [--value 2500000]
                              [--adv 0.10] [--watchlist watchlist.json]
                              [--api URL] [--max-retries 4] [--json]

    python3 auren_sentinel.py --json | jq .alerts
"""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

API_DEFAULT = "https://auren-api-8yrq.onrender.com"
USER_AGENT = "auren-sentinel/2.0"

WATCHLIST: Dict[str, Dict[str, float]] = {
    "Balanced 60/40": {"SPY": 0.60, "TLT": 0.40},
    "AI Momentum": {"NVDA": 0.40, "MSFT": 0.30, "GOOGL": 0.15, "AMZN": 0.15},
    "Defensive Income": {"JNJ": 0.30, "PG": 0.25, "KO": 0.25, "WMT": 0.20},
    "Crypto Beta": {"BTC-USD": 0.60, "ETH-USD": 0.40},
}


class AurenError(RuntimeError):
    """A request that could not be completed after retries."""


class AurenClient:
    """Minimal JSON client with bounded retries and Retry-After support."""

    RETRYABLE_STATUS = {408, 425, 429, 500, 502, 503, 504}

    def __init__(self, base_url: str = API_DEFAULT, max_retries: int = 4,
                 timeout: float = 60.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.max_retries = max(1, max_retries)
        self.timeout = timeout

    def _once(self, method: str, path: str,
              payload: Optional[Dict[str, Any]]) -> Tuple[Dict[str, Any], float]:
        data = json.dumps(payload).encode() if payload is not None else None
        req = urllib.request.Request(
            self.base_url + path, method=method, data=data,
            headers={"content-type": "application/json", "user-agent": USER_AGENT})
        started = time.monotonic()
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            body = json.load(resp)
        return body, time.monotonic() - started

    def request(self, method: str, path: str,
                payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        last: Optional[BaseException] = None
        for attempt in range(self.max_retries):
            try:
                body, elapsed = self._once(method, path, payload)
                if isinstance(body, dict):
                    body.setdefault("_elapsed_s", round(elapsed, 3))
                return body
            except urllib.error.HTTPError as exc:
                last = exc
                if exc.code not in self.RETRYABLE_STATUS:
                    raise AurenError(f"{method} {path}: HTTP {exc.code} {exc.reason}") from exc
                retry_after = exc.headers.get("Retry-After") if exc.headers else None
                delay = float(retry_after) if retry_after and retry_after.isdigit() else 1.5 ** attempt
            except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
                last = exc
                delay = 1.5 ** attempt
            time.sleep(delay + random.uniform(0, 0.3) * attempt)
        raise AurenError(f"{method} {path}: unreachable after {self.max_retries} attempts: {last}")


def load_watchlist(path: Optional[str]) -> Dict[str, Dict[str, float]]:
    if not path:
        return dict(WATCHLIST)
    with open(path, encoding="utf-8") as fh:
        raw = json.load(fh)
    if not isinstance(raw, dict) or not raw:
        raise AurenError(f"{path}: expected a non-empty object of portfolio -> weights")
    return {str(k): {str(t): float(w) for t, w in v.items()} for k, v in raw.items()}


def check_health(client: AurenClient) -> Dict[str, Any]:
    health = client.request("GET", "/healthz")
    if health.get("status") != "healthy":
        raise AurenError(f"API is not healthy: {health}")
    return health


def score_portfolios(client: AurenClient, watchlist: Dict[str, Dict[str, float]],
                     value: float, adv: float) -> List[Dict[str, Any]]:
    universe = client.request("GET", "/universe")
    known = set(universe.get("sectors", {})) | set(universe.get("assets", []))
    results: List[Dict[str, Any]] = []
    for name, weights in watchlist.items():
        unknown = sorted(t for t in weights if known and t not in known)
        risk = client.request("POST", "/risk", {"weights": weights})
        liq = client.request("POST", "/liquidity",
                             {"weights": weights, "portfolio_value": value,
                              "adv_participation": adv})
        hits = risk.get("hits") or [[0, ""]]
        top_points, top_hit = max(hits, key=lambda h: h[0])
        results.append({
            "portfolio": name,
            "weights": weights,
            "unknown_tickers": unknown,
            "score": int(risk.get("score", 0)),
            "level": risk.get("level", "?"),
            "reasons": risk.get("reasons", []),
            "top_hit_points": int(top_points),
            "top_hit": top_hit,
            "max_days_to_exit": liq.get("max_days_to_exit"),
        })
    return results


def alerts_for(results: List[Dict[str, Any]]) -> List[str]:
    out = []
    for row in results:
        if row["score"] >= 70 or row["top_hit_points"] >= 20:
            out.append(f"{row['portfolio']}: score {row['score']} ({row['level']}) - {row['top_hit']}")
    return out


def encode_attestation(client: AurenClient, worst: Dict[str, Any]) -> Dict[str, Any]:
    weights = worst["weights"]
    top_asset = max(weights, key=weights.get) if weights else ""
    return client.request("POST", "/attest/encode",
                          {"score": worst["score"], "level": worst["level"],
                           "top_asset": top_asset})


def run(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default="auren_report.json")
    ap.add_argument("--value", type=float, default=2_500_000, help="portfolio value for the exit model")
    ap.add_argument("--adv", type=float, default=0.10, help="max ADV participation, 0-1")
    ap.add_argument("--watchlist", help="JSON file: {portfolio: {ticker: weight}}")
    ap.add_argument("--api", default=os.environ.get("AUREN_API_URL", API_DEFAULT))
    ap.add_argument("--max-retries", type=int, default=4)
    ap.add_argument("--json", action="store_true", help="print the report instead of writing --out")
    args = ap.parse_args(argv)

    if not 0 < args.adv <= 1:
        ap.error("--adv must be in (0, 1]")
    try:
        client = AurenClient(args.api, max_retries=args.max_retries)
        health = check_health(client)
        results = score_portfolios(client, load_watchlist(args.watchlist), args.value, args.adv)
        alerts = alerts_for(results)
        worst = max(results, key=lambda r: r["score"])
        attest = encode_attestation(client, worst)
        report = {
            "api": args.api,
            "health": health,
            "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "results": results,
            "alerts": alerts,
            "worst_portfolio": worst["portfolio"],
            "attestation": attest,
        }
        if args.json:
            print(json.dumps(report, indent=2))
        else:
            for row in results:
                exit_days = row["max_days_to_exit"]
                print(f"{row['portfolio']:18} score={row['score']:>3} {row['level']:6} "
                      f"exit<={exit_days}d  top hit: {row['top_hit']}")
                if row["unknown_tickers"]:
                    print(f"  unknown tickers: {', '.join(row['unknown_tickers'])}")
            print(f"\nWorst portfolio: {worst['portfolio']} (score {worst['score']})")
            print(f"ERC-8021 attestation: {str(attest.get('payload_hex', attest))[:160]}")
            print(f"\nAlerts: {len(alerts)}")
            for alert in alerts:
                print("  !", alert)
            with open(args.out, "w", encoding="utf-8") as fh:
                json.dump(report, fh, indent=2)
            print(f"Report written to {args.out}")
        return 1 if alerts else 0
    except AurenError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(run())
