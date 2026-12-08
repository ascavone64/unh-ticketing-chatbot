import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
CLAUDE_MODEL = os.environ.get("CLAUDE_MODEL", "claude-haiku-4-5")
OFFLINE_MODE = os.environ.get("OFFLINE_MODE", "false").strip().lower() == "true"

# Which workbook to load. Defaults to the synthetic sample made by
# scripts/make_sample_data.py. Point it at the anonymized real export locally
# (that file is never committed).
SAMPLE_DATA_FILE = PROJECT_ROOT / "data" / "sample_workbook.xlsx"
DATA_FILE = PROJECT_ROOT / os.environ.get("DATA_FILE", "data/sample_workbook.xlsx")
USING_SAMPLE_DATA = DATA_FILE.resolve() == SAMPLE_DATA_FILE.resolve()

CACHE_PATH = PROJECT_ROOT / "cache" / "query_cache.json"
LOG_PATH = PROJECT_ROOT / "logs" / "api_usage.log"

# $/1M tokens, for rough local cost logging. Update if CLAUDE_MODEL changes tier.
MODEL_PRICING = {
    "claude-haiku-4-5": {"input": 1.00, "output": 5.00},
    "claude-sonnet-5": {"input": 2.00, "output": 10.00},
    "claude-opus-5": {"input": 5.00, "output": 25.00},
}
