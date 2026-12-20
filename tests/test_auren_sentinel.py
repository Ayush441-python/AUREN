"""Offline tests for scripts/auren_sentinel.py (no network, no extra deps).

Runs under pytest, or directly: python3 tests/test_auren_sentinel.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

import auren_sentinel as sentinel  # noqa: E402


class FlakyClient(sentinel.AurenClient):
    """Fails the first N attempts, then answers like the live API."""

    def __init__(self, failures, code=503, answer=None):
        super().__init__("http://test", max_retries=4)
        self.failures = failures
        self.code = code
        self.answer = answer or {"ok": True}
        self.attempts = 0

    def _once(self, method, path, payload):
        self.attempts += 1
        if self.attempts <= self.failures:
            import urllib.error
            raise urllib.error.HTTPError(self.base_url + path, self.code,
                                         "boom", {}, None)
        return dict(self.answer), 0.01


class StubClient(sentinel.AurenClient):
    """Answers each path from a dict, records the order of requests."""

    def __init__(self, answers):
        super().__init__("http://test")
        self.answers = answers
        self.seen = []

    def request(self, method, path, payload=None):
        self.seen.append((method, path))
        if path == "/universe":
            return self.answers["universe"]
        if path == "/risk":
            return self.answers["risk"][tuple(sorted(payload["weights"]))]
        if path == "/liquidity":
            return {"max_days_to_exit": 0.5}
        if path == "/attest/encode":
            return {"payload_hex": "0xabc", **payload}
        raise AssertionError(path)


def test_alerts_policy():
    rows = [
        {"portfolio": "A", "score": 70, "level": "High", "top_hit_points": 5, "top_hit": "x"},
        {"portfolio": "B", "score": 10, "level": "Low", "top_hit_points": 20, "top_hit": "y"},
        {"portfolio": "C", "score": 69, "level": "Medium", "top_hit_points": 19, "top_hit": "z"},
    ]
    alerts = sentinel.alerts_for(rows)
    assert len(alerts) == 2 and alerts[0].startswith("A:") and alerts[1].startswith("B:")


def test_retry_then_success():
    client = FlakyClient(failures=2)
    assert client.request("GET", "/healthz") == {"ok": True, "_elapsed_s": 0.01}
    assert client.attempts == 3


def test_non_retryable_raises():
    client = FlakyClient(failures=1, code=404)
    try:
        client.request("GET", "/healthz")
        raise AssertionError("should have raised")
    except sentinel.AurenError as exc:
        assert "HTTP 404" in str(exc)
    assert client.attempts == 1


def test_score_portfolios_and_unknown_tickers():
    client = StubClient({
        "universe": {"sectors": {"NVDA": "Semi"}, "assets": ["BTC-USD"]},
        "risk": {("NVDA", "ZZZZ"): {"score": 42, "level": "Medium",
                                    "hits": [[10, "a"], [25, "b"]], "reasons": []}},
    })
    rows = sentinel.score_portfolios(client, {"P": {"NVDA": 0.5, "ZZZZ": 0.5}}, 1e6, 0.1)
    assert rows[0]["unknown_tickers"] == ["ZZZZ"]
    assert rows[0]["top_hit_points"] == 25 and rows[0]["top_hit"] == "b"
    assert ("POST", "/risk") in client.seen and ("POST", "/liquidity") in client.seen


def test_attestation_uses_top_weight():
    client = StubClient({"universe": {"sectors": {}}})
    out = sentinel.encode_attestation(client, {"score": 80, "level": "High",
                                               "weights": {"A": 0.2, "B": 0.8}})
    assert out["top_asset"] == "B" and out["score"] == 80


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
    print("all passed")
