#!/usr/bin/env python3
"""
AUREN Risk Dashboard CLI - Standalone zero-dependency Python 3 client.

Calls the live production AUREN API for four portfolios, prints a ranked
risk table, and writes a static HTML report.

MIT License - No wallet connect, no private keys, no backend.
"""

import argparse
import json
import sys
import time
import urllib.request
import urllib.error
from datetime import datetime
from typing import Any, Dict, List

API_URL = "https://auren-api-8yrq.onrender.com/risk"
MAX_RETRIES = 4
INITIAL_BACKOFF = 2.0

PORTFOLIOS = {
    "Big Tech + ETH": {"NVDA": 40, "MSFT": 30, "GOOGL": 15, "ETH-USD": 15},
    "Equal-weight 4": {"SPY": 25, "QQQ": 25, "GLD": 25, "TLT": 25},
    "Crypto heavy": {"BTC-USD": 50, "ETH-USD": 30, "SOL-USD": 20},
    "Dividend + gold": {"JNJ": 40, "PG": 30, "GLD": 30},
}


def call_api(weights: Dict[str, float], period: str = "2y") -> Dict[str, Any]:
    """Call the AUREN /risk endpoint with retries and exponential backoff."""
    payload = json.dumps({"weights": weights, "period": period}).encode("utf-8")
    
    last_error = None
    for attempt in range(MAX_RETRIES):
        try:
            req = urllib.request.Request(
                API_URL,
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=60) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError) as e:
            last_error = e
            if attempt < MAX_RETRIES - 1:
                backoff = INITIAL_BACKOFF * (2 ** attempt)
                print(f"  Retry {attempt + 1}/{MAX_RETRIES} after {backoff:.1f}s...", file=sys.stderr)
                time.sleep(backoff)
    
    raise RuntimeError(f"API unreachable after {MAX_RETRIES} attempts: {last_error}")


def fetch_all_portfolios() -> List[Dict[str, Any]]:
    """Fetch risk data for all portfolios."""
    results = []
    for name, weights in PORTFOLIOS.items():
        print(f"Fetching {name}...", file=sys.stderr)
        try:
            data = call_api(weights)
            results.append({
                "name": name,
                "weights": weights,
                "data": data,
            })
        except RuntimeError as e:
            print(f"ERROR: {e}", file=sys.stderr)
            sys.exit(1)
    return results


def print_table(results: List[Dict[str, Any]]) -> None:
    """Print a ranked risk table to stdout."""
    sorted_results = sorted(results, key=lambda r: r["data"]["score"], reverse=True)
    
    print()
    print(f"{'portfolio':<20} {'score':>5} {'level':<8} {'vol':>10} {'mdd':>10} {'top_w':>8}")
    
    for r in sorted_results:
        d = r["data"]
        vol = d.get("volatility", 0)
        mdd = d.get("max_drawdown", 0)
        top_w = d.get("concentration", {}).get("top_weight", 0)
        
        print(f"{r['name']:<20} {d['score']:>5} {d['level']:<8} {vol:>9.2%} {mdd:>9.2%} {top_w:>8.2f}")


def print_reasons(results: List[Dict[str, Any]]) -> None:
    """Print risk reasons for each portfolio."""
    print("\nReasons returned for portfolios:")
    print("-" * 80)
    
    for r in results:
        d = r["data"]
        reasons = d.get("reasons", [])
        if reasons:
            print(f"\n{r['name']}:")
            for reason in reasons:
                print(f"  {reason}")


def generate_html(results: List[Dict[str, Any]], output_path: str) -> None:
    """Generate a static HTML report."""
    sorted_results = sorted(results, key=lambda r: r["data"]["score"], reverse=True)
    timestamp = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
    
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>AUREN Risk Dashboard</title>
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Oxygen, Ubuntu, Cantarell, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            padding: 2rem;
            color: #333;
        }}
        .container {{
            max-width: 1200px;
            margin: 0 auto;
            background: white;
            border-radius: 12px;
            box-shadow: 0 20px 60px rgba(0,0,0,0.3);
            overflow: hidden;
        }}
        header {{
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 2rem;
            text-align: center;
        }}
        header h1 {{ font-size: 2.5rem; margin-bottom: 0.5rem; }}
        header p {{ opacity: 0.9; font-size: 1rem; }}
        .content {{ padding: 2rem; }}
        table {{
            width: 100%;
            border-collapse: collapse;
            margin: 2rem 0;
            font-size: 0.95rem;
        }}
        th {{
            background: #667eea;
            color: white;
            padding: 1rem;
            text-align: left;
            font-weight: 600;
        }}
        td {{
            padding: 1rem;
            border-bottom: 1px solid #e0e0e0;
        }}
        tr:hover {{ background: #f5f5f5; }}
        .level {{
            display: inline-block;
            padding: 0.25rem 0.75rem;
            border-radius: 4px;
            font-weight: 600;
            font-size: 0.85rem;
        }}
        .level.Low {{ background: #d4edda; color: #155724; }}
        .level.Medium {{ background: #fff3cd; color: #856404; }}
        .level.High {{ background: #f8d7da; color: #721c24; }}
        .portfolio-card {{
            background: #f8f9fa;
            border-radius: 8px;
            padding: 1.5rem;
            margin: 1.5rem 0;
            border-left: 4px solid #667eea;
        }}
        .portfolio-card h3 {{
            color: #667eea;
            margin-bottom: 1rem;
            font-size: 1.3rem;
        }}
        .reasons {{
            list-style: none;
            margin-top: 1rem;
        }}
        .reasons li {{
            padding: 0.5rem 0;
            padding-left: 1.5rem;
            position: relative;
        }}
        .reasons li:before {{
            content: "•";
            position: absolute;
            left: 0;
            color: #667eea;
            font-weight: bold;
        }}
        .weights {{
            display: flex;
            flex-wrap: wrap;
            gap: 0.5rem;
            margin-top: 0.5rem;
        }}
        .weight-tag {{
            background: #e9ecef;
            padding: 0.25rem 0.75rem;
            border-radius: 4px;
            font-size: 0.85rem;
            font-family: monospace;
        }}
        footer {{
            background: #f8f9fa;
            padding: 1.5rem;
            text-align: center;
            color: #6c757d;
            font-size: 0.9rem;
            border-top: 1px solid #e0e0e0;
        }}
        .disclaimer {{
            background: #fff3cd;
            border-left: 4px solid #ffc107;
            padding: 1rem;
            margin: 1.5rem 0;
            border-radius: 4px;
        }}
    </style>
</head>
<body>
    <div class="container">
        <header>
            <h1>🎯 AUREN Risk Dashboard</h1>
            <p>Live Portfolio Risk Analysis • Generated {timestamp}</p>
        </header>
        
        <div class="content">
            <h2 style="margin-bottom: 1rem;">Portfolio Risk Summary</h2>
            <table>
                <thead>
                    <tr>
                        <th>Portfolio</th>
                        <th>Score</th>
                        <th>Level</th>
                        <th>Volatility</th>
                        <th>Max Drawdown</th>
                        <th>Top Weight</th>
                    </tr>
                </thead>
                <tbody>
"""
    
    for r in sorted_results:
        d = r["data"]
        vol = d.get("volatility", 0)
        mdd = d.get("max_drawdown", 0)
        top_w = d.get("concentration", {}).get("top_weight", 0)
        level = d["level"]
        
        html += f"""                    <tr>
                        <td><strong>{r['name']}</strong></td>
                        <td>{d['score']}</td>
                        <td><span class="level {level}">{level}</span></td>
                        <td>{vol:.2%}</td>
                        <td>{mdd:.2%}</td>
                        <td>{top_w:.2%}</td>
                    </tr>
"""
    
    html += """                </tbody>
            </table>
            
            <h2 style="margin: 2rem 0 1rem;">Detailed Analysis</h2>
"""
    
    for r in sorted_results:
        d = r["data"]
        reasons = d.get("reasons", [])
        
        html += f"""            <div class="portfolio-card">
                <h3>{r['name']}</h3>
                <div><strong>Risk Score:</strong> {d['score']} ({d['level']})</div>
                <div><strong>Volatility:</strong> {d.get('volatility', 0):.2%}</div>
                <div><strong>Max Drawdown:</strong> {d.get('max_drawdown', 0):.2%}</div>
                <div><strong>Top Holding:</strong> {d.get('concentration', {}).get('top_asset', 'N/A')} ({d.get('concentration', {}).get('top_weight', 0):.2%})</div>
                <div style="margin-top: 0.5rem;"><strong>Weights:</strong></div>
                <div class="weights">
"""
        
        for ticker, weight in r["weights"].items():
            html += f'                    <span class="weight-tag">{ticker}: {weight}%</span>\n'
        
        html += "                </div>\n"
        
        if reasons:
            html += '                <ul class="reasons">\n'
            for reason in reasons:
                html += f'                    <li>{reason}</li>\n'
            html += "                </ul>\n"
        
        html += "            </div>\n"
    
    html += f"""            <div class="disclaimer">
                <strong>⚠️ Disclaimer:</strong> Analytics only, not investment advice. Past performance does not predict future results.
            </div>
        </div>
        
        <footer>
            <p>Powered by AUREN API • Data from live production endpoint</p>
            <p>MIT Licensed • No wallet connect, no private keys, no backend</p>
        </footer>
    </div>
</body>
</html>
"""
    
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html)
    
    print(f"\n✓ HTML report written to {output_path}", file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(
        description="AUREN Risk Dashboard - Live portfolio risk analysis"
    )
    parser.add_argument(
        "--json",
        metavar="FILE",
        help="Also dump raw API responses to a JSON file",
    )
    args = parser.parse_args()
    
    print("AUREN Risk Dashboard CLI", file=sys.stderr)
    print(f"Calling live API: {API_URL}", file=sys.stderr)
    print("-" * 80, file=sys.stderr)
    
    results = fetch_all_portfolios()
    
    print_table(results)
    print_reasons(results)
    
    generate_html(results, "dashboard.html")
    
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(results, f, indent=2)
        print(f"✓ Raw responses written to {args.json}", file=sys.stderr)
    
    print("\n✓ Done!", file=sys.stderr)


if __name__ == "__main__":
    main()
