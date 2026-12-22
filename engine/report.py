import json
import math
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


def _numbers(text: str) -> list[float | str]:
    numbers = []
    for token in NUM.findall(text):
        value = float(token.replace(",", ""))
        # Preserve an out-of-range token as text so it can be flagged without
        # overflowing int() or emitting non-standard Infinity in the API JSON.
        numbers.append(value if math.isfinite(value) else token)
    return numbers


def unverified_numbers(report: str, metrics: dict) -> list[float | str]:
    """Numbers in the report that do not appear in the metrics JSON.
    Fractions count as matching their percentage (0.34 matches 34).
    Small whole numbers (1-10) and 100 are ignored. Out-of-range report
    numbers are returned as strings and cannot verify other numbers."""
    allowed = set()
    for v in _numbers(json.dumps(metrics, default=str)):
        if isinstance(v, str):
            continue
        allowed.add(v)
        if math.isfinite(v * 100):
            allowed.add(v * 100)
    bad = []
    for v in _numbers(report):
        if isinstance(v, str):
            bad.append(v)
            continue
        if v == int(v) and (v <= 10 or v == 100):
            continue
        if not any(abs(v - a) <= 0.51 for a in allowed):
            bad.append(v)
    return bad
