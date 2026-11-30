import json
import re

import requests

from engine.env import load_env, setting

load_env()

SYSTEM = (
    "You are a risk analyst writing for a beginner investor. "
    "Use ONLY the numbers in the JSON you are given and never invent new numbers. "
    "Explain the 3 biggest risks and why each matters, in short paragraphs. "
    "Then list general ways people reduce these kinds of risk. "
    "Never tell the user to buy or sell any specific asset. "
    "End with: 'Analytics only, not investment advice. Past data does not predict the future.'"
)

NUM = re.compile(r"\d+(?:,\d{3})*(?:\.\d+)?")


def clean_output(text: str) -> str:
    """Remove <think>...</think> blocks that some open models add."""
    return re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()


def _sanitize_for_report(metrics: dict) -> dict:
    """Strip massive timeseries and chart data before sending to LLM.
    
    The raw analysis object contains hundreds of daily points across
    `price_series`, `drawdown_series`, and `dates` (~35,000+ chars), which
    causes rate-limit / TPM 413 errors on Groq / LLM providers.
    The narrative only requires core risk metrics, stress tests, exposures, and reasons.
    """
    if not isinstance(metrics, dict):
        return metrics
    # Drop timeseries fields
    chart_keys = {"price_series", "drawdown_series", "dates"}
    cleaned = {k: v for k, v in metrics.items() if k not in chart_keys}
    return cleaned


def ai_report(metrics: dict, base_url: str, api_key: str, model: str,
              timeout: int = 120) -> str:
    """Call any OpenAI-compatible chat endpoint (Groq, Ollama, OpenRouter, ...)."""
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    
    clean_metrics = _sanitize_for_report(metrics)
    is_groq = "groq.com" in (base_url or "")
    is_gpt_oss = "gpt-oss" in (model or "")

    # For standard chat completions
    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": f"Portfolio metrics JSON:\n{json.dumps(clean_metrics, default=str)}"},
    ]

    payload: dict = {
        "model": model or ("llama-3.3-70b-versatile" if is_groq else "gpt-4o-mini"),
        "messages": messages,
        "temperature": 0.3,
        "max_tokens": 2048,
    }

    if is_gpt_oss:
        # gpt-oss uses max_completion_tokens and reasoning_format or reasoning_effort
        payload.pop("max_tokens", None)
        payload["max_completion_tokens"] = 4096
        payload["reasoning_format"] = "hidden"
        effort = setting("LLM_REASONING_EFFORT") or "low"
        payload["reasoning_effort"] = effort

    r = requests.post(base_url.rstrip("/") + "/chat/completions",
                      json=payload, headers=headers, timeout=timeout)
    if not r.ok:
        detail = r.text.strip()[:400]
        # If the specific model or parameter failed on Groq, fallback cleanly to llama-3.3-70b-versatile
        if is_groq and payload.get("model") != "llama-3.3-70b-versatile":
            fallback_payload = {
                "model": "llama-3.3-70b-versatile",
                "messages": messages,
                "temperature": 0.3,
                "max_tokens": 2048,
            }
            fb_r = requests.post(base_url.rstrip("/") + "/chat/completions",
                                 json=fallback_payload, headers=headers, timeout=timeout)
            if fb_r.ok:
                msg = fb_r.json()["choices"][0]["message"]
                text = clean_output(msg.get("content") or "")
                if text:
                    return text
        raise RuntimeError(f"LLM HTTP {r.status_code}: {detail or r.reason}")
    msg = r.json()["choices"][0]["message"]
    text = clean_output(msg.get("content") or "")
    if not text:
        raise RuntimeError("The model returned an empty answer")
    return text


def _numbers(text: str) -> list[float]:
    return [float(m.replace(",", "")) for m in NUM.findall(text)]


BPS_PATTERN = re.compile(r"(?P<val>\d+(?:,\d{3})*(?:\.\d+)?)\s*(?:basis\s+points?|bps\b)", re.IGNORECASE)
PCT_PATTERN = re.compile(r"(?P<val>\d+(?:,\d{3})*(?:\.\d+)?)\s*%", re.IGNORECASE)


def unverified_numbers(report: str, metrics: dict) -> list[float]:
    """Numbers in the report that do not appear in the metrics JSON.
    Fractions count as matching their percentage (0.25 matches 25%)
    and basis points (0.25 matches 2,500 basis points).
    Small whole numbers (1-10) and 100 are ignored unless explicitly tagged with units."""
    raw_nums = _numbers(json.dumps(metrics, default=str))
    allowed_raw = set(raw_nums)
    allowed_pct = {v * 100 for v in raw_nums}
    allowed_bps = {v * 10000 for v in raw_nums}

    bps_starts = {m.start(): float(m.group("val").replace(",", "")) for m in BPS_PATTERN.finditer(report)}
    pct_starts = {m.start(): float(m.group("val").replace(",", "")) for m in PCT_PATTERN.finditer(report)}

    bad = []
    for m in NUM.finditer(report):
        val = float(m.group().replace(",", ""))
        start = m.start()

        is_bps = start in bps_starts
        is_pct = start in pct_starts

        if val == int(val) and (val <= 10 or val == 100) and not is_bps and not is_pct:
            continue

        if is_bps:
            if not any(abs(val - a) <= 0.51 for a in allowed_bps):
                bad.append(val)
        elif is_pct:
            if not any(abs(val - a) <= 0.51 for a in allowed_pct):
                bad.append(val)
        else:
            allowed = allowed_raw | allowed_pct
            if not any(abs(val - a) <= 0.51 for a in allowed):
                bad.append(val)

    return bad