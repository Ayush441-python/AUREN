# AUREN

> **See the risk before it sees you.**  
> *Financial risk intelligence · Analytics only, not investment advice.*

AUREN is an open-source, deterministic risk engine for portfolios of stocks and crypto. It measures portfolio risk with plain, tested mathematics, stress-tests against market shocks, and explains findings in transparent language without hallucinations.

---

## What AUREN Measures

1. **Concentration Risk:**
   - **Top Weight:** Percentage of the portfolio in the single largest holding.
   - **Effective Number of Assets ($1 / \text{HHI}$):** Inverse Herfindahl-Hirschman Index showing how many equal-weight assets the portfolio behaves like.
2. **Sector Exposure & Hidden Bets:**
   - Catches portfolios that look diversified across names but are concentrated in a single sector (e.g. Big Tech + correlated assets).
3. **Volatility (Annualised):**
   - Annualised standard deviation of daily portfolio returns ($\sigma \times \sqrt{252}$).
4. **Maximum Drawdown:**
   - Worst peak-to-trough decline over the 2-year lookback period.
5. **Correlation Heatmap & Clustering:**
   - Asset pairwise correlation matrix, highlighting pairs moving tightly together ($r > 0.70$).
6. **Scenario Stress Tests:**
   - Preset shocks (*Big Tech falls 20%*, *Crypto crash 40%*, *NVDA falls 15%*, *Broad selloff*) and custom per-sector sliders with dollar impact estimates.
7. **Liquidity Check (Days to Exit):**
   - Estimated trading days to liquidate each holding assuming 10% of 30-day Average Daily Volume (ADV).
8. **AI Risk Report:**
   - AI report (via Groq/OpenAI/Anthropic) grounded strictly on the deterministic metrics JSON—explains numbers without inventing them.

---

## Transparent Risk Score Rules (0–100)

Every point added to the 0–100 risk score comes with a clear, audited rule:

| Condition / Trigger | Points | Rule Reason Displayed |
| :--- | :---: | :--- |
| **Top holding $> 30\%$** | +20 | Largest holding is $X\%$ (over 30%) |
| **Effective assets $< 4$** | +15 | Behaves like only $X$ assets |
| **Annualised Volatility $> 30\%$** | +20 | Volatility is $X\%$ a year (over 30%) |
| **Max Drawdown $< -30\%$** | +15 | Worst past fall was $X\%$ (deeper than -30%) |
| **Correlated Pairs $\ge 2$ ($r > 0.7$)** | +15 | $N$ pairs of assets move closely together |
| **Sector Concentration $> 50\%$** | +15 | $X\%$ sits in one sector |

- **0 – 34:** Low Risk
- **35 – 64:** Medium Risk
- **65 – 100:** High Risk

---

## Quickstart & Local Setup

### 1. Clone & Install
```bash
git clone https://github.com/Ayush441-python/AUREN.git
cd AUREN
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Configure Environment Secrets
Create `.streamlit/secrets.toml` or `.env`:
```toml
LLM_BASE_URL = "https://api.groq.com/openai/v1"
LLM_MODEL = "openai/gpt-oss-120b"
LLM_REASONING_EFFORT = "low"
LLM_API_KEY = "your-api-key-here"
```

### 3. Run the Streamlit Dashboard
```bash
streamlit run app.py
```
Open [http://localhost:8501](http://localhost:8501) in your browser.

### 4. Run the Next.js Institutional Workstation (New)
```bash
cd web
npm install
npm run dev
```
Open [http://localhost:3000](http://localhost:3000) for the Next.js institutional workstation with Recharts, interactive stress testing sandbox, audited math proofs, and Base wallet integration.

### 5. Run the Risk API (FastAPI)
```bash
uvicorn api:app --reload --port 8000
```
- API Docs: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
- Interactive Swagger UI to test `/risk` requests.
- **Classic Web frontend:** served at [http://127.0.0.1:8000/app/](http://127.0.0.1:8000/app/).

### 6. Run the Test Suite
```bash
pytest
```

---

## Risk API Example

### `POST /risk`

**Request:**
```json
{
  "weights": {
    "NVDA": 40,
    "MSFT": 30,
    "GOOGL": 20,
    "ETH-USD": 10
  }
}
```

**Response:**
```json
{
  "score": 70,
  "level": "High",
  "reasons": [
    "Largest holding is 40% (over 30%)",
    "Behaves like only 3.3 assets",
    "2 pairs of assets move closely together",
    "90.0% sits in one sector"
  ],
  "concentration": {
    "top_asset": "NVDA",
    "top_weight": 0.4,
    "effective_assets": 3.3333333333333335
  },
  "volatility": 0.285,
  "max_drawdown": -0.221,
  "sector_exposure": {
    "Big Tech": 0.9,
    "Crypto": 0.1
  },
  "stress": {
    "Big Tech falls 20%": -0.18,
    "NVDA falls 15%": -0.06,
    "Crypto crash 40%": -0.04,
    "Broad selloff": -0.165
  },
  "disclaimer": "Analytics only, not investment advice."
}
```

---

## Risk Monitor (scripts/risk_monitor.py)

Monitor Auren portfolio risk with Python 3.10+ and the standard library. No
installation or API key is required. The script checks `GET /healthz`, then sends
`POST /risk` with `{"weights": portfolio}` for each portfolio. The default API is
`https://auren-api-8yrq.onrender.com`.


```sh
python3 scripts/risk_monitor.py
python3 scripts/risk_monitor.py --portfolio 'income={"SPY":0.6,"GLD":0.4}' \
  --portfolio 'gold={"GLD":1}'
python3 scripts/risk_monitor.py --api-base https://auren-api-8yrq.onrender.com \
  --state auren_monitor_state.json --timeout 30 --json
python3 -m unittest tests.test_risk_monitor -v
```

Each run includes these built-ins:

| Portfolio | Weights |
| --- | --- |
| `tech-heavy` | NVDA 0.3, MSFT 0.3, AAPL 0.2, SPY 0.2 |
| `crypto-core` | BTC-USD 0.5, ETH-USD 0.3, SPY 0.2 |
| `balanced` | SPY 0.4, GLD 0.2, MSFT 0.2, BTC-USD 0.2 |

`--portfolio NAME=JSON` is repeatable and adds to the built-ins. Reusing a name
replaces that portfolio. Weights must be finite, nonnegative numbers, with at
least one positive weight; they are sent as provided. `--timeout` is the timeout
in seconds for each request (default: 30). `--json` prints one structured JSON
report instead of the console report.

The state file defaults to `auren_monitor_state.json` relative to the current
working directory. It maps portfolio names to `{score, timestamp, runs}`;
timestamps use UTC and `runs` counts successful score observations. Missing files
start a new baseline. A first observation has `drift=null` and is stable.
Subsequent drift is the new score minus the previously saved score:

| Absolute drift | Classification |
| --- | --- |
| Less than 2 | Stable |
| 2 through 5, inclusive | Watch |
| Greater than 5 | Alert |

Both increases and decreases can trigger alerts. Successful observations update
the state even during an alert. Failed portfolios retain their previous state;
portfolios omitted from a later invocation also retain their saved entries.
State writes use an atomic replacement. Invalid state is reported and left
untouched.

Scores are accepted as finite numbers or numeric strings under `score`,
`risk_score`, or `riskScore`, either at the top level or inside `data` or `result`.
Missing scores report the raw response keys. HTTP, connection, and non-JSON
errors appear in the report. Health failures include unsuccessful requests and
explicit unhealthy indicators in a JSON response.

Exit codes:

- `0`: Health passed and no portfolio triggered an alert. A watch classification
  alone exits `0`.
- `2`: Any alert or health failure. Invalid CLI arguments also exit `2`.

Portfolio and state errors appear in the report but do not change the exit code;
use the report to distinguish successful scores from missing observations.

Example console output after a previous successful run (illustrative scores):

```text
Health: OK
tech-heavy: score=48.20 drift=+1.20 STABLE runs=2
crypto-core: score=72.50 drift=+5.50 ALERT runs=2
balanced: score=35.00 drift=-2.00 WATCH runs=2
State: auren_monitor_state.json
```

The example exits `2` because `crypto-core` triggered an alert. On a first run,
the drift field reads `n/a (first run)`. The unittest suite mocks all HTTP calls
and makes no network requests.

---

## Disclaimer

**Analytics only, not investment advice.** Past performance and statistical correlations do not guarantee future results. AUREN never provides buy, sell, or individualized investment advice.

\




