"""Run once before a live demo (with OFFLINE_MODE=false and a real API key)
to populate the local cache for every example question, so the presentation
never depends on a fresh API call succeeding in real time.

Usage: py scripts/precache_examples.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from data_loader import load_consolidated_table
from example_questions import EXAMPLE_QUESTIONS
from query_engine import answer_question

if __name__ == "__main__":
    df = load_consolidated_table()
    for q in EXAMPLE_QUESTIONS:
        print(f"\n--- {q}")
        result = answer_question(df, q)
        print(result["answer"])
    print(f"\nDone. {len(EXAMPLE_QUESTIONS)} example questions cached.")
