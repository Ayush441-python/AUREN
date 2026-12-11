#!/usr/bin/env python3
"""Monitor Auren portfolio risk and persist scores between runs.

Usage:
    python3 risk_monitor.py
    python3 risk_monitor.py --portfolio 'custom={"SPY": 0.6, "GLD": 0.4}'
    python3 risk_monitor.py --api-base https://auren-api-8yrq.onrender.com \
        --state auren_monitor_state.json --timeout 30 --json

Custom portfolios supplement the three built-ins; reusing a name replaces it.
Exit status is 2 for a health failure or an alert; otherwise it is 0.
Portfolio and state errors appear in the report. The module uses only the
Python 3.10+ standard library.
"""

import argparse
import datetime
import json
import pathlib
import urllib.error
import urllib.parse
import urllib.request


DEFAULT_API_BASE = "https://auren-api-8yrq.onrender.com"
BUILTIN_PORTFOLIOS = {
    "tech-heavy": {"NVDA": 0.3, "MSFT": 0.3, "AAPL": 0.2, "SPY": 0.2},
    "crypto-core": {"BTC-USD": 0.5, "ETH-USD": 0.3, "SPY": 0.2},
    "balanced": {"SPY": 0.4, "GLD": 0.2, "MSFT": 0.2, "BTC-USD": 0.2},
}
SCORE_KEYS = ("score", "risk_score", "riskScore")


class MonitorError(Exception):
    """An expected request, response, or state error."""


def finite_number(value):
    """Accept finite numbers, excluding booleans and numeric strings."""
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and value == value
        and value not in (float("inf"), float("-inf"))
    )


def classify_drift(drift):
    """Classify signed drift: <2 stable, 2 through 5 watch, >5 alert."""
    if drift is None or abs(drift) < 2:
        return "stable"
    if abs(drift) <= 5:
        return "watch"
    return "alert"


def raw_keys(payload):
    """Describe response keys, including the supported nested containers."""
    if not isinstance(payload, dict):
        return f"<non-object {type(payload).__name__}>"
    parts = [repr(list(payload.keys()))]
    for name in ("data", "result"):
        if isinstance(payload.get(name), dict):
            parts.append(f"{name}={list(payload[name].keys())!r}")
    return "; ".join(parts)


def extract_score(payload):
    """Find a finite numeric score at the top level or under data/result."""
    if isinstance(payload, dict):
        containers = [payload]
        containers.extend(
            payload[key]
            for key in ("data", "result")
            if isinstance(payload.get(key), dict)
        )
        for container in containers:
            for key in SCORE_KEYS:
                if key not in container:
                    continue
                value = container[key]
                if isinstance(value, str):
                    try:
                        value = float(value)
                    except ValueError:
                        continue
                if finite_number(value):
                    return value
    raise MonitorError(f"No valid numeric risk score; raw keys: {raw_keys(payload)}")


def request_json(url, timeout, payload=None):
    """Send GET or JSON POST, converting transport/JSON errors to MonitorError."""
    headers = {"Accept": "application/json"}
    data = None
    if payload is not None:
        data = json.dumps(payload, allow_nan=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(
        url,
        data=data,
        headers=headers,
        method="POST" if payload is not None else "GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status = response.getcode()
            if status is not None and not 200 <= status < 300:
                raise MonitorError(f"HTTP {status} for {url}")
            body = response.read()
    except urllib.error.HTTPError as exc:
        raise MonitorError(f"HTTP {exc.code} for {url}: {exc.reason}") from exc
    except MonitorError:
        raise
    except Exception as exc:
        raise MonitorError(f"Request failed for {url}: {exc}") from exc
    try:
        return json.loads(body)
    except (ValueError, UnicodeError) as exc:
        raise MonitorError(f"Non-JSON response from {url}: {exc}") from exc


def check_health(api_base, timeout):
    """Require an HTTP-successful JSON response with no explicit failure flag."""
    payload = request_json(f"{api_base}/healthz", timeout)
    if isinstance(payload, dict):
        if payload.get("ok") is False or payload.get("healthy") is False:
            raise MonitorError("Health endpoint reported failure")
        status = payload.get("status")
        if isinstance(status, str) and status.lower() in {
            "error", "fail", "failed", "unhealthy", "down", "degraded",
        }:
            raise MonitorError(f"Health endpoint reported {status!r}")
    elif payload is False or payload is None:
        raise MonitorError("Health endpoint reported failure")


def load_state(path):
    """Read a portfolio-name mapping; an absent file starts a fresh baseline."""
    path = pathlib.Path(path)
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, UnicodeError) as exc:
        raise MonitorError(f"Cannot read state {path}: {exc}") from exc
    if not isinstance(state, dict):
        raise MonitorError(f"Invalid state {path}: expected a portfolio mapping")
    for name, entry in state.items():
        if (
            not isinstance(entry, dict)
            or not finite_number(entry.get("score"))
            or not isinstance(entry.get("timestamp"), str)
            or not isinstance(entry.get("runs"), int)
            or isinstance(entry.get("runs"), bool)
            or entry["runs"] < 1
        ):
            raise MonitorError(f"Invalid state entry for {name!r} in {path}")
    return state


def save_state(path, state):
    """Replace the state atomically, keeping the old file if writing fails."""
    path = pathlib.Path(path)
    temporary = path.with_name(path.name + ".tmp")
    try:
        serialized = json.dumps(state, indent=2, sort_keys=True, allow_nan=False)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary.write_text(serialized + "\n", encoding="utf-8")
        temporary.replace(path)
    except (OSError, ValueError, UnicodeError) as exc:
        raise MonitorError(f"Cannot write state {path}: {exc}") from exc


def parse_portfolio(argument):
    """Parse a named portfolio without silently normalizing its weights."""
    name, separator, text = argument.partition("=")
    name = name.strip()
    if not separator or not name:
        raise argparse.ArgumentTypeError("portfolio must be NAME=JSON")
    try:
        weights = json.loads(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid portfolio JSON: {exc}") from exc
    if not isinstance(weights, dict) or not weights:
        raise argparse.ArgumentTypeError("portfolio JSON must be a nonempty object")
    for symbol, weight in weights.items():
        if not symbol.strip() or not finite_number(weight) or weight < 0:
            raise argparse.ArgumentTypeError(
                "portfolio symbols must be nonempty and weights finite nonnegative numbers"
            )
    if not any(weight > 0 for weight in weights.values()):
        raise argparse.ArgumentTypeError("portfolio must include a positive weight")
    return name, weights


def positive_timeout(argument):
    try:
        value = float(argument)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("timeout must be a positive number") from exc
    if not finite_number(value) or value <= 0:
        raise argparse.ArgumentTypeError("timeout must be a finite positive number")
    return value


def print_report(report, as_json):
    if as_json:
        print(json.dumps(report, indent=2, allow_nan=False))
        return
    health = report["health"]
    if health["ok"]:
        print("Health: OK")
    else:
        print(f"Health: ERROR - {health['error']}")
    for portfolio in report["portfolios"]:
        if "error" in portfolio:
            print(f"{portfolio['name']}: ERROR - {portfolio['error']}")
            continue
        drift = portfolio["drift"]
        change = "n/a (first run)" if drift is None else f"{drift:+.2f}"
        print(
            f"{portfolio['name']}: score={portfolio['score']:.2f} "
            f"drift={change} {portfolio['classification'].upper()} "
            f"runs={portfolio['runs']}"
        )
    for error in report["errors"]:
        print(f"ERROR: {error}")
    if report["state_saved"]:
        print(f"State: {report['state_file']}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--portfolio", action="append", type=parse_portfolio, default=[],
        metavar="NAME=JSON", help="add a portfolio (repeatable; duplicate names replace)",
    )
    parser.add_argument("--api-base", default=DEFAULT_API_BASE)
    parser.add_argument("--state", default="auren_monitor_state.json")
    parser.add_argument("--timeout", type=positive_timeout, default=30.0)
    parser.add_argument("--json", action="store_true", help="emit a JSON report")
    args = parser.parse_args(argv)
    api_base = args.api_base.rstrip("/")
    parsed_base = urllib.parse.urlsplit(api_base)
    if parsed_base.scheme not in ("http", "https") or not parsed_base.netloc:
        parser.error("--api-base must be an HTTP(S) URL")
    portfolios = {name: dict(weights) for name, weights in BUILTIN_PORTFOLIOS.items()}
    portfolios.update(args.portfolio)
    timestamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
    report = {
        "timestamp": timestamp,
        "health": {"ok": False},
        "portfolios": [],
        "errors": [],
        "state_file": str(args.state),
        "state_saved": False,
    }
    state = None
    try:
        state = load_state(args.state)
    except MonitorError as exc:
        report["errors"].append(str(exc))
    try:
        check_health(api_base, args.timeout)
        report["health"] = {"ok": True}
    except MonitorError as exc:
        report["health"]["error"] = str(exc)

    if state is not None:
        for name, weights in portfolios.items():
            try:
                payload = request_json(
                    f"{api_base}/risk", args.timeout, {"weights": weights}
                )
                score = extract_score(payload)
                previous = state.get(name)
                drift = None if previous is None else score - previous["score"]
                if drift is not None and not finite_number(drift):
                    raise MonitorError("Risk score drift is not a finite number")
                runs = 1 if previous is None else previous["runs"] + 1
                state[name] = {"score": score, "timestamp": timestamp, "runs": runs}
                report["portfolios"].append({
                    "name": name,
                    "score": score,
                    "previous_score": None if previous is None else previous["score"],
                    "drift": drift,
                    "classification": classify_drift(drift),
                    "runs": runs,
                })
            except MonitorError as exc:
                report["portfolios"].append({"name": name, "error": str(exc)})
        try:
            save_state(args.state, state)
            report["state_saved"] = True
        except MonitorError as exc:
            report["errors"].append(str(exc))

    failed = (
        not report["health"]["ok"]
        or any(
            entry.get("classification") == "alert"
            for entry in report["portfolios"]
        )
    )
    report["exit_code"] = 2 if failed else 0
    print_report(report, args.json)
    return report["exit_code"]


if __name__ == "__main__":
    raise SystemExit(main())
