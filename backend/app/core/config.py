import os
from typing import List
from dotenv import load_dotenv

load_dotenv()

# Default CORS origins – used when BACKEND_CORS_ORIGINS env var is not set.
_DEFAULT_CORS_ORIGINS: List[str] = [
    "https://aurenfrontend-delta.vercel.app",
    "https://aurenfrontend-five.vercel.app",
    "https://auren-api-8yrq.onrender.com",
    "https://scrapertweeter3-prog.github.io",
    "http://localhost:3000",
    "http://localhost:5500",
    "http://localhost:8000",
    "http://localhost:8080",
    "http://127.0.0.1:3000",
    "http://127.0.0.1:5500",
    "http://127.0.0.1:8000",
    "http://127.0.0.1:8080",
]

# Allow the origin list to be overridden at deploy time via a comma-separated
# environment variable (e.g. BACKEND_CORS_ORIGINS=https://a.example.com,https://b.example.com).
_raw_origins = os.getenv("BACKEND_CORS_ORIGINS")
if _raw_origins:
    _parsed = [o.strip() for o in _raw_origins.split(",") if o.strip()]
    BACKEND_CORS_ORIGINS: List[str] = _parsed
else:
    BACKEND_CORS_ORIGINS: List[str] = list(_DEFAULT_CORS_ORIGINS)

# Regex that matches additional allowed origins without listing them explicitly.
# Covers *.vercel.app (existing) and *.github.io (GitHub Pages demos).
CORS_ORIGIN_REGEX: str = r"^https://.*\.(vercel\.app|github\.io)$"


class Settings:
    PROJECT_NAME: str = "AUREN Risk API"
    VERSION: str = "1.0.0"
    API_V1_STR: str = ""

    # CORS Origins
    BACKEND_CORS_ORIGINS: List[str] = BACKEND_CORS_ORIGINS
    CORS_ORIGIN_REGEX: str = CORS_ORIGIN_REGEX

    # LLM Settings
    LLM_BASE_URL: str = os.getenv("LLM_BASE_URL", "https://api.groq.com/openai/v1")
    LLM_MODEL: str = os.getenv("LLM_MODEL", "openai/gpt-oss-120b")
    LLM_API_KEY: str = os.getenv("LLM_API_KEY", "")

    # Web3 / Base RPC
    BASE_RPC_URL: str = os.getenv("BASE_RPC_URL", "https://mainnet.base.org")


settings = Settings()
