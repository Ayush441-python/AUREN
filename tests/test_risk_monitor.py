"""Offline unittest coverage for the Auren risk monitor."""

import contextlib
import http.client
import io
import json
import pathlib
import tempfile
import unittest
import urllib.error
from unittest.mock import MagicMock, patch

import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))

import risk_monitor as monitor


def response(payload=None, *, body=None, status=200):
    mocked = MagicMock()
    mocked.__enter__.return_value = mocked
    mocked.getcode.return_value = status
    mocked.read.return_value = (
        json.dumps(payload).encode("utf-8") if body is None else body
    )
    return mocked


class DriftTests(unittest.TestCase):
    def test_drift_thresholds(self):
        cases = (
            (None, "stable"), (0, "stable"), (1.999, "stable"),
            (-1.999, "stable"), (2, "watch"), (-2, "watch"),
            (3.5, "watch"), (-3.5, "watch"), (5, "watch"),
            (-5, "watch"), (5.001, "alert"), (-5.001, "alert"),
        )
        for drift, expected in cases:
            with self.subTest(drift=drift):
                self.assertEqual(monitor.classify_drift(drift), expected)


class ScoreTests(unittest.TestCase):
    def test_supported_shapes(self):
        for key in ("score", "risk_score", "riskScore"):
            for container in (None, "data", "result"):
                payload = {key: 42.5}
                if container:
                    payload = {container: payload}
                with self.subTest(key=key, container=container):
                    self.assertEqual(monitor.extract_score(payload), 42.5)

    def test_zero_string_and_fallback(self):
        self.assertEqual(monitor.extract_score({"score": 0}), 0)
        self.assertEqual(monitor.extract_score({"risk_score": "12.75"}), 12.75)
        self.assertEqual(
            monitor.extract_score({"score": None, "data": {"riskScore": 9}}), 9
        )

    def test_missing_score_reports_raw_keys(self):
        with self.assertRaises(monitor.MonitorError) as caught:
            monitor.extract_score({"message": "pending", "data": {"other": 1}})
        self.assertIn("raw keys", str(caught.exception))
        self.assertIn("message", str(caught.exception))
        self.assertIn("other", str(caught.exception))

    def test_invalid_scores_are_errors(self):
        for invalid in (None, True, False, [], {}, "oops", "NaN", "inf", float("nan")):
            with self.subTest(value=invalid):
                with self.assertRaises(monitor.MonitorError):
                    monitor.extract_score({"score": invalid})
        with self.assertRaises(monitor.MonitorError):
            monitor.extract_score([1, 2])


class StateTests(unittest.TestCase):
    def test_roundtrip_and_missing_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory) / "nested" / "state.json"
            self.assertEqual(monitor.load_state(path), {})
            state = {
                "balanced": {
                    "score": 17.5,
                    "timestamp": "2026-12-11T00:00:00+00:00",
                    "runs": 3,
                },
            }
            monitor.save_state(path, state)
            self.assertEqual(monitor.load_state(path), state)
            self.assertFalse(path.with_name("state.json.tmp").exists())

    def test_malformed_state_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory) / "state.json"
            for text in ("not JSON", "[]", '{"balanced": {"score": 3}}'):
                with self.subTest(text=text):
                    path.write_text(text, encoding="utf-8")
                    with self.assertRaises(monitor.MonitorError):
                        monitor.load_state(path)


class RequestTests(unittest.TestCase):
    @patch("urllib.request.urlopen")
    def test_http_and_non_json_errors(self, urlopen):
        url = "https://example.test/risk"
        failures = (
            urllib.error.HTTPError(url, 503, "Unavailable", {}, None),
            urllib.error.URLError("offline"),
            TimeoutError("timed out"),
            http.client.IncompleteRead(b"partial response", 100),
            response(body=b"<html>bad gateway</html>"),
            response(body=b"\xff"),
            response({}, status=500),
        )
        for failure in failures:
            with self.subTest(failure=type(failure).__name__):
                urlopen.reset_mock()
                if isinstance(failure, Exception):
                    urlopen.side_effect = failure
                else:
                    urlopen.side_effect = None
                    urlopen.return_value = failure
                with self.assertRaises(monitor.MonitorError):
                    monitor.request_json(url, 1, {"weights": {"SPY": 1}})

    @patch("urllib.request.urlopen")
    def test_interrupted_response_read_is_reported(self, urlopen):
        interrupted = response({})
        interrupted.read.side_effect = http.client.IncompleteRead(b"{", 10)
        urlopen.return_value = interrupted
        with self.assertRaises(monitor.MonitorError):
            monitor.request_json("https://example.test/risk", 1)


class MainTests(unittest.TestCase):
    @patch("urllib.request.urlopen")
    def test_full_main_success_writes_state(self, urlopen):
        urlopen.side_effect = [
            response({"status": "ok"}), response({"score": 20}),
            response({"data": {"risk_score": 30}}),
            response({"result": {"riskScore": 10}}),
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory) / "state.json"
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = monitor.main(["--state", str(path), "--timeout", "5", "--json"])
            self.assertEqual(code, 0)
            report = json.loads(output.getvalue())
            self.assertTrue(report["health"]["ok"])
            self.assertEqual(report["exit_code"], 0)
            self.assertTrue(report["state_saved"])
            state = monitor.load_state(path)
            self.assertEqual(set(state), set(monitor.BUILTIN_PORTFOLIOS))
            self.assertEqual(state["tech-heavy"]["score"], 20)
            for entry in state.values():
                self.assertEqual(entry["runs"], 1)
                self.assertTrue(entry["timestamp"].endswith("+00:00"))
            self.assertEqual(urlopen.call_count, 4)
            health = urlopen.call_args_list[0].args[0]
            self.assertEqual(health.get_method(), "GET")
            self.assertEqual(health.full_url, monitor.DEFAULT_API_BASE + "/healthz")
            self.assertIsNone(health.data)
            for call, weights in zip(
                urlopen.call_args_list[1:], monitor.BUILTIN_PORTFOLIOS.values()
            ):
                request = call.args[0]
                self.assertEqual(request.get_method(), "POST")
                self.assertEqual(request.full_url, monitor.DEFAULT_API_BASE + "/risk")
                self.assertEqual(json.loads(request.data), {"weights": weights})
                self.assertEqual(request.get_header("Content-type"), "application/json")
                self.assertEqual(call.kwargs["timeout"], 5)

    @patch("urllib.request.urlopen")
    def test_signed_drift_runs_and_alert_exit(self, urlopen):
        urlopen.side_effect = [
            response({"ok": True}), response({"score": 16}),
            response({"score": 25}), response({"score": 30}),
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory) / "state.json"
            monitor.save_state(path, {
                name: {"score": 10, "timestamp": "previous", "runs": 2}
                for name in monitor.BUILTIN_PORTFOLIOS
            })
            # A decreasing score is still an alert when its magnitude exceeds 5.
            state = monitor.load_state(path)
            state["crypto-core"]["score"] = 31
            state["balanced"]["score"] = 28
            monitor.save_state(path, state)
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = monitor.main(["--state", str(path), "--json"])
            self.assertEqual(code, 2)
            entries = json.loads(output.getvalue())["portfolios"]
            self.assertEqual([entry["drift"] for entry in entries], [6, -6, 2])
            self.assertEqual(
                [entry["classification"] for entry in entries],
                ["alert", "alert", "watch"],
            )
            self.assertTrue(all(entry["runs"] == 3 for entry in entries))
            self.assertEqual(monitor.load_state(path)["crypto-core"]["score"], 25)

    @patch("urllib.request.urlopen")
    def test_watch_without_alert_exits_zero(self, urlopen):
        urlopen.side_effect = [response({"ok": True})] + [
            response({"score": score}) for score in (11, 12, 5)
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory) / "state.json"
            monitor.save_state(path, {
                name: {"score": 10, "timestamp": "previous", "runs": 1}
                for name in monitor.BUILTIN_PORTFOLIOS
            })
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = monitor.main(["--state", str(path)])
            self.assertEqual(code, 0)
            self.assertIn("drift=+1.00 STABLE", output.getvalue())
            self.assertIn("drift=+2.00 WATCH", output.getvalue())
            self.assertIn("drift=-5.00 WATCH", output.getvalue())

    @patch("urllib.request.urlopen")
    def test_repeatable_custom_portfolios_are_additive(self, urlopen):
        urlopen.side_effect = [response({"ok": True})] + [
            response({"score": 1}) for _ in range(5)
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory) / "state.json"
            with contextlib.redirect_stdout(io.StringIO()):
                code = monitor.main([
                    "--state", str(path), "--api-base", "https://example.test/api/",
                    "--portfolio", 'income={"SPY": 0.6, "GLD": 0.4}',
                    "--portfolio", 'single={"MSFT": 1}',
                ])
            self.assertEqual(code, 0)
            self.assertEqual(
                set(monitor.load_state(path)),
                set(monitor.BUILTIN_PORTFOLIOS) | {"income", "single"},
            )
            self.assertEqual(
                urlopen.call_args_list[0].args[0].full_url,
                "https://example.test/api/healthz",
            )
            self.assertEqual(
                json.loads(urlopen.call_args_list[-1].args[0].data),
                {"weights": {"MSFT": 1}},
            )

    @patch("urllib.request.urlopen")
    def test_health_failure_returns_two(self, urlopen):
        for health in (
            response({"status": "unhealthy"}),
            urllib.error.URLError("offline"),
            response(body=b"not JSON"),
        ):
            with self.subTest(health=type(health).__name__):
                urlopen.side_effect = [health] + [response({"score": 2}) for _ in range(3)]
                with tempfile.TemporaryDirectory() as directory:
                    output = io.StringIO()
                    with contextlib.redirect_stdout(output):
                        code = monitor.main([
                            "--state", str(pathlib.Path(directory) / "state.json"), "--json",
                        ])
                    self.assertEqual(code, 2)
                    self.assertFalse(json.loads(output.getvalue())["health"]["ok"])

    @patch("urllib.request.urlopen")
    def test_risk_error_preserves_previous_score_and_continues(self, urlopen):
        urlopen.side_effect = [
            response({"ok": True}), response({"message": "score missing"}),
            response(body=b"<html>error</html>"), response({"score": 12}),
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory) / "state.json"
            old = {"score": 8, "timestamp": "previous", "runs": 4}
            monitor.save_state(path, {"tech-heavy": old})
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = monitor.main(["--state", str(path), "--json"])
            self.assertEqual(code, 0)
            report = json.loads(output.getvalue())
            self.assertIn("raw keys", report["portfolios"][0]["error"])
            self.assertIn("message", report["portfolios"][0]["error"])
            self.assertIn("Non-JSON", report["portfolios"][1]["error"])
            state = monitor.load_state(path)
            self.assertEqual(state["tech-heavy"], old)
            self.assertNotIn("crypto-core", state)
            self.assertEqual(state["balanced"]["score"], 12)

    @patch("urllib.request.urlopen")
    def test_invalid_state_is_reported_and_left_untouched(self, urlopen):
        urlopen.return_value = response({"ok": True})
        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory) / "state.json"
            path.write_text("broken", encoding="utf-8")
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = monitor.main(["--state", str(path), "--json"])
            self.assertEqual(code, 0)
            self.assertFalse(json.loads(output.getvalue())["state_saved"])
            self.assertEqual(path.read_text(encoding="utf-8"), "broken")

    @patch("urllib.request.urlopen")
    def test_state_write_failure_is_reported(self, urlopen):
        urlopen.side_effect = [response({"ok": True})] + [
            response({"score": 1}) for _ in range(3)
        ]
        with tempfile.TemporaryDirectory() as directory:
            # The state file's parent is a regular file, so state writing fails.
            parent = pathlib.Path(directory) / "regular-file"
            parent.write_text("keep", encoding="utf-8")
            output = io.StringIO()
            with patch.object(monitor, "load_state", return_value={}):
                with contextlib.redirect_stdout(output):
                    code = monitor.main(["--state", str(parent / "state.json"), "--json"])
            self.assertEqual(code, 0)
            report = json.loads(output.getvalue())
            self.assertFalse(report["state_saved"])
            self.assertIn("Cannot write state", report["errors"][0])


if __name__ == "__main__":
    unittest.main()
