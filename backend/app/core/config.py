import os
from pathlib import Path

from dotenv import load_dotenv

# The .env file sits in the backend root, one level above app/.
BACKEND_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BACKEND_DIR / ".env")

DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL is not set")

GEMINI_API_KEY = os.getenv("OPENROUTER_API_KEY")

APP_TITLE = os.getenv("APP_TITLE") or "Nonprofit Verification Agent"

# Rates for the cost estimate shown per call. Set these in .env if they change.
LLM_INPUT_USD_PER_MILLION = float(os.getenv("LLM_INPUT_USD_PER_MILLION", "0.30"))
LLM_OUTPUT_USD_PER_MILLION = float(os.getenv("LLM_OUTPUT_USD_PER_MILLION", "2.50"))

CORS_ORIGINS = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "https://voice-agent-non-profits.vercel.app",
]
