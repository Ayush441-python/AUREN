#!/usr/bin/env python3
"""
AUREN Risk Alert Monitor
Scheduled risk monitoring with Discord alerts on material changes.

Usage:
    python3 auren_risk_alert.py                    # live API
    python3 auren_risk_alert.py --mock             # offline demo
    DISCORD_WEBHOOK_URL=... python3 auren_risk_alert.py
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Optional, Dict, Any

try:
    import requests
except ImportError:
    print("ERROR: 'requests' package required. Install: pip install requests", file=sys.stderr)
    sys.exit(2)

API_URL = "https://auren-api-8yrq.onrender.com/risk"
STATE_FILE = Path(".auren_risk_state.json")
DEFAULT_DELTA = 10
MAX_RETRIES = 5
INITIAL_BACKOFF = 2.0


def fetch_risk(weights: Dict[str, float], timeout: int = 60) -> Dict[str, Any]:
    """POST /risk with exponential backoff for Render cold starts."""
    payload = {"weights": weights}
    backoff = INITIAL_BACKOFF
    last_err = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            r = requests.post(API_URL, json=payload, timeout=timeout)
            if r.status_code == 200:
                return r.json()
            if r.status_code in (502, 503, 504):
                last_err = f"HTTP {r.status_code}"
            else:
                raise RuntimeError(f"API error {r.status_code}: {r.text[:200]}")
        except requests.exceptions.RequestException as e:
            last_err = str(e)
        if attempt < MAX_RETRIES:
            time.sleep(backoff)
            backoff *= 2
    raise RuntimeError(f"Failed after {MAX_RETRIES} attempts: {last_err}")


def load_state(path: Path) -> Optional[Dict[str, Any]]:
    if path.exists():
        try:
            return json.loads(path.read_text())
        except (json.JSONDecodeError, OSError):
            return None
    return None


def save_state(path: Path, state: Dict[str, Any]) -> None:
    path.write_text(json.dumps(state, indent=2))


def should_alert(prev: Optional[Dict[str, Any]], score: int, level: str, delta: int) -> bool:
    if prev is None:
        return True
    if prev.get("level") != level:
        return True
    prev_score = prev.get("score", 0)
    if abs(score - prev_score) >= delta:
        return True
    return False


def send_discord(webhook_url: str, title: str, body: str) -> bool:
    payload = {
        "embeds": [{
            "title": title,
            "description": body,
            "color": 0xFF5500,
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }]
    }
    try:
        r = requests.post(webhook_url, json=payload, timeout=15)
        return 200 <= r.status_code < 300
    except Exception as e:
        print(f"Discord send failed: {e}", file=sys.stderr)
        return False


def mock_risk() -> Dict[str, Any]:
    """Offline mock: deterministic risk response."""
    return {
        "score": 65,
        "level": "High",
        "concentration": {"top_weight": 0.40, "effective_assets": 3.2},
        "volatility": 0.35,
        "max_drawdown": -0.42,
        "sector_exposure": {"Big Tech": 0.85},
        "correlated_pairs": [["NVDA", "MSFT", 0.92]],
        "stress": {"Big Tech falls 20%": -0.17},
        "hits": [
            [20, "Largest holding is 40% (over 30%) (+20 pts)"],
            [15, "Volatility is 35% a year (over 30%)"],
            [15, "Worst past fall was -42% (deeper than -30%)"],
            [15, "85% sits in one sector"],
        ],
        "normalized_weights": {"NVDA": 0.40, "MSFT": 0.30, "GOOGL": 0.15, "ETH-USD": 0.15},
    }


def build_alert_body(data: Dict[str, Any]) -> str:
    score = data.get("score", "?")
    level = data.get("level", "?")
    hits = data.get("hits", [])
    weights = data.get("normalized_weights", {})
    lines = [f"**Score:** {score}  |  **Level:** {level}", ""]
    if weights:
        w_str = ", ".join(f"{k}: {v:.0%}" for k, v in weights.items())
        lines.append(f"**Weights:** {w_str}")
    if hits:
        lines.append("")
        lines.append("**Top risk hits:**")
        for h in hits[:5]:
            if isinstance(h, list) and len(h) >= 2:
                lines.append(f"• {h[1]}")
            else:
                lines.append(f"• {h}")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="AUREN Risk Alert Monitor")
    parser.add_argument("--mock", action="store_true", help="Offline demo mode")
    parser.add_argument("--delta", type=int, default=DEFAULT_DELTA,
                        help=f"Score change threshold to alert (default {DEFAULT_DELTA})")
    parser.add_argument("--state-file", type=str, default=str(STATE_FILE),
                        help="Path to state file")
    parser.add_argument("--weights", type=str, default=None,
                        help='JSON weights, e.g. \'{"NVDA":40,"MSFT":30}\'')
    args = parser.parse_args()

    state_path = Path(args.state_file)
    webhook_url = os.environ.get("DISCORD_WEBHOOK_URL", "")

    if args.mock:
        data = mock_risk()
    else:
        weights = json.loads(args.weights) if args.weights else {
            "NVDA": 40, "MSFT": 30, "GOOGL": 15, "ETH-USD": 15
        }
        print(f"Fetching risk from {API_URL} ...")
        data = fetch_risk(weights)

    score = data.get("score", 0)
    level = data.get("level", "Unknown")
    print(f"Score: {score}  Level: {level}")

    prev = load_state(state_path)
    alert = should_alert(prev, score, level, args.delta)

    new_state = {"score": score, "level": level, "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    save_state(state_path, new_state)

    if alert:
        body = build_alert_body(data)
        title = f"🚨 AUREN Risk Alert — {level} (score {score})"
        if webhook_url:
            ok = send_discord(webhook_url, title, body)
            print(f"Discord alert sent: {ok}")
        else:
            print(f"[no DISCORD_WEBHOOK_URL] Would alert:\n{title}\n{body}")
        return 1
    else:
        print("No material change — alert suppressed.")
        return 0


if __name__ == "__main__":
    sys.exit(main())
