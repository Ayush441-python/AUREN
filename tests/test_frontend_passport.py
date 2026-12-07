import json
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend" / "index.html"


def _passport_serials(portfolios):
    source = FRONTEND.read_text(encoding="utf-8")
    start = source.index("function computePortfolioArchetype(d) {")
    end = source.index("\n    }\n\n    function setShareTheme", start) + len("\n    }")
    function_source = source[start:end]
    cases = [
        {
            "score": 50,
            "volatility": 0.1801,
            "normalized_weights": weights,
            "concentration": {
                "top_asset": "AAPL",
                "top_weight": 0.75,
                "effective_assets": 1.6,
            },
            "sector_exposure": {"Big Tech": 0.75, "Crypto": 0.25},
        }
        for weights in portfolios
    ]
    script = (
        f"{function_source}\n"
        f"const cases = {json.dumps(cases)};\n"
        "process.stdout.write(JSON.stringify(cases.map((d) => "
        "computePortfolioArchetype(d).serial)));"
    )
    node = shutil.which("node")
    assert node, "node executable is required to run the passport serial test"
    result = subprocess.run(
        [node, "-e", script],
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(result.stdout)


def test_passport_serial_distinguishes_holdings():
    usdt_serial, dai_serial = _passport_serials(
        [
            {"AAPL": 0.75, "USDT": 0.25},
            {"AAPL": 0.75, "DAI": 0.25},
        ]
    )
    assert usdt_serial != dai_serial


def test_passport_serial_is_stable_when_holdings_are_reordered():
    first, second = _passport_serials(
        [
            {"AAPL": 0.75, "USDT": 0.25},
            {"USDT": 0.25, "AAPL": 0.75},
        ]
    )
    assert first == second
