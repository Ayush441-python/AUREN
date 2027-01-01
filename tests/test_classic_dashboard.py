"""Regression tests for the static Classic dashboard's /risk error handling (#602).

The handler is extracted from ``frontend/index.html`` and executed with Node so the
tests exercise the shipped code itself (no duplicated re-implementation), with
``fetch``, ``document`` and ``renderAllViews`` stubbed.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / "frontend" / "index.html"

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node is required")

GOOD_RISK = {
    "level": "Medium",
    "score": 54,
    "volatility": 0.21,
    "max_drawdown": 0.13,
    "concentration": {"effective_assets": 2.4, "top_weight": 0.5, "top_asset": "MSFT"},
    "dates": ["2026-01-02"],
}
OLD_RISK = {"level": "Low", "score": 12, "volatility": 0.05, "concentration": {}}


def _extract_handler(src: str) -> str:
    start = src.index("async function analyzePortfolio(")
    brace = src.index("{", start)
    depth = 0
    for i in range(brace, len(src)):
        if src[i] == "{":
            depth += 1
        elif src[i] == "}":
            depth -= 1
            if depth == 0:
                return src[start : i + 1]
    raise AssertionError("unterminated analyzePortfolio")


def _run(tmp_path: Path, response_js: str, *, weights: dict[str, float], name: str) -> dict[str, Any]:
    handler = _extract_handler(INDEX.read_text(encoding="utf-8"))
    script = f"""
const OLD_RISK = {json.dumps(OLD_RISK)};
const state = {json.dumps({"weights": {"AAPL": 1}, "portfolioName": "Classic"})};
state.riskData = OLD_RISK;
const texts = {json.dumps({"activePortfolioTitle": "Classic", "engineStatusText": ""})};
const els = {{}};
function el(id) {{
  if (!els[id]) els[id] = {{ textContent: texts[id] || "" }};
  return els[id];
}}
const document = {{ getElementById: el }};
let renders = 0;
let rendered = null;
function renderAllViews(d) {{ renders += 1; rendered = d; }}
const fetch = {response_js};
{handler}
(async () => {{
  await analyzePortfolio({json.dumps(weights)}, {json.dumps(name)});
  console.log(JSON.stringify({{
    weights: state.weights,
    portfolioName: state.portfolioName,
    riskData: state.riskData,
    title: el("activePortfolioTitle").textContent,
    status: el("engineStatusText").textContent,
    renders,
    rendered,
  }}));
}})();
"""
    path = tmp_path / "harness.js"
    path.write_text(script, encoding="utf-8")
    out = subprocess.run(["node", str(path)], capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout.strip().splitlines()[-1])


def _ok_response(data: Any) -> str:
    return (
        "async () => ({ ok: true, status: 200, "
        f"json: () => Promise.resolve({json.dumps(data)}) }})"
    )


def _error_response(status: int, data: Any) -> str:
    return (
        f"async () => ({{ ok: false, status: {status}, "
        f"json: () => Promise.resolve({json.dumps(data)}) }})"
    )


def test_successful_analysis_commits_portfolio_and_risk(tmp_path: Path) -> None:
    result = _run(
        tmp_path,
        _ok_response(GOOD_RISK),
        weights={"MSFT": 0.5, "AAPL": 0.5},
        name="MSFT / AAPL",
    )
    assert result["portfolioName"] == "MSFT / AAPL"
    assert result["weights"] == {"MSFT": 0.5, "AAPL": 0.5}
    assert result["title"] == "MSFT / AAPL"
    assert result["riskData"] == GOOD_RISK
    assert result["renders"] == 1
    assert result["status"] == "Live Engine · Base Mainnet"


def test_rejected_analysis_keeps_previous_portfolio_and_shows_reason(tmp_path: Path) -> None:
    result = _run(
        tmp_path,
        _error_response(400, {"detail": "weights must be non-negative: NVDA:-1"}),
        weights={"NVDA": -1},
        name="NVDA:-1",
    )
    # Previous name, weights and risk data stay together; the error object never lands in riskData.
    assert result["portfolioName"] == "Classic"
    assert result["weights"] == {"AAPL": 1}
    assert result["riskData"] == OLD_RISK
    assert result["title"] == "Classic"
    assert result["renders"] == 0
    assert "NVDA:-1" in result["status"]
    assert result["status"].startswith("Engine Notice")


def test_network_failure_keeps_previous_portfolio(tmp_path: Path) -> None:
    result = _run(
        tmp_path,
        'async () => { throw new Error("offline") }',
        weights={"NVDA": 1},
        name="NVDA",
    )
    assert result["portfolioName"] == "Classic"
    assert result["weights"] == {"AAPL": 1}
    assert result["riskData"] == OLD_RISK
    assert result["renders"] == 0
    assert result["status"].startswith("Engine Notice")
