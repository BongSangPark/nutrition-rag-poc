"""Load only explicitly selected settings from the shared API key file."""
import os
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent
API_KEYS = ("OPENAI_API_KEY", "ANTHROPIC_API_KEY")


def load_settings():
    local = dotenv_values(ROOT / ".env", encoding="utf-8-sig", interpolate=False)
    keys_file = os.getenv("AI_KEYS_FILE") or local.get("AI_KEYS_FILE")
    keys = local
    if keys_file:
        path = ROOT / Path(keys_file).expanduser()
        keys = dotenv_values(path, encoding="utf-8-sig", interpolate=False) if path.is_file() else {}
    for name in API_KEYS:
        if keys.get(name):
            os.environ.setdefault(name, keys[name].strip())
    for name in ("DATABASE_URL", "DATABASE_URL_UNPOOLED", "OPENAI_MODEL", "EVAL_MODEL",
                 "OCR_MODEL", "FASTEMBED_CACHE_PATH", "BGE_MIN_SCORE", "BGE_MODEL_PATH"):
        if local.get(name):
            os.environ.setdefault(name, local[name].strip())
