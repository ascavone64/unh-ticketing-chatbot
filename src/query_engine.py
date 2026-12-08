"""Translates a plain-English question into a small pandas query via Claude,
runs it locally against the consolidated table, and formats a plain-English
answer -- without ever sending raw ticket rows to the API.

Cost-control design (see PROJECT.md):
- One Claude call per question, short prompt in, short JSON out.
- Local JSON cache keyed by normalized question text + model, so repeated
  questions during development/rehearsal never re-hit the API.
- OFFLINE_MODE serves cache-only, for UI iteration with zero API spend.
- Every live call is logged (question, tokens, estimated cost) to LOG_PATH.
"""

import json
import re
import time
from datetime import date, time as dt_time
from pathlib import Path

import anthropic
import pandas as pd

from chart_builder import _fallback_y_label, extract_series
from config import (
    ANTHROPIC_API_KEY,
    CACHE_PATH,
    CLAUDE_MODEL,
    LOG_PATH,
    MODEL_PRICING,
    OFFLINE_MODE,
)

MAX_TOKENS = 700

QUERY_RESULT_SCHEMA = {
    "type": "object",
    "properties": {
        "pandas_code": {
            "type": "string",
            "description": (
                "Python statements using the pre-loaded DataFrame `df` and "
                "`pd` (pandas) that compute a variable named `result`. "
                "`result` must be a pandas Series, DataFrame, or a plain "
                "number/string."
            ),
        },
        "result_label": {
            "type": "string",
            "description": "Short human label for what `result` represents, e.g. 'Average student attendance share by day of week'.",
        },
        "chart_type": {
            "type": "string",
            "enum": ["bar", "line", "pie", "none"],
            "description": "Best chart type for `result`, or 'none' if the question is a single fact with no useful chart.",
        },
        "x_axis_label": {
            "type": "string",
            "description": "Plain-English axis title for the categories (first column/index of `result`), e.g. 'Fan', 'Ticket type', 'Game date'.",
        },
        "y_axis_label": {
            "type": "string",
            "description": (
                "Plain-English axis title for the numbers in `result`, saying what they "
                "measure with units, e.g. 'Games attended', 'Total attendance', "
                "'Student share (%)'. Describe the measure, never a raw column name."
            ),
        },
    },
    "required": ["pandas_code", "result_label", "chart_type", "x_axis_label", "y_axis_label"],
    "additionalProperties": False,
}

# Disallow anything beyond simple pandas/data manipulation. Defense-in-depth
# for a local single-user demo -- not a hardened multi-tenant sandbox.
FORBIDDEN_PATTERNS = re.compile(
    r"\b(import|open|exec|eval|compile|getattr|setattr|delattr|globals|locals|"
    r"__\w+__|os\.|sys\.|subprocess|input\()",
)

SAFE_BUILTINS = {
    "len": len, "round": round, "sorted": sorted, "min": min, "max": max,
    "sum": sum, "abs": abs, "range": range, "enumerate": enumerate,
    "list": list, "dict": dict, "set": set, "tuple": tuple, "str": str,
    "int": int, "float": float, "bool": bool,
}


def build_schema_description(df: pd.DataFrame) -> str:
    def sample_values(col, n=12):
        vals = df[col].dropna().unique().tolist()
        vals = sorted(vals, key=str)[:n]
        return ", ".join(str(v) for v in vals)

    return f"""The DataFrame `df` has one row per scanned ticket at a UNH Athletics game.
Columns:
- fan_label (str): anonymized fan, e.g. 'Name 12'. The same person has the same
  label across all games. Use it for distinct-attendee counts
  (df['fan_label'].nunique()) and loyalty/leaderboard questions (rank fans by
  distinct game_date attended); showing these labels in `result` is fine.
- event_code (str): e.g. 'MH17'.
- event_full_name (str): e.g. "UNH Men's Hockey vs. UMass".
- price_level_code (int 1-7): seating/price tier.
- price_type_code (str): raw ticket type code, e.g. 'ST', 'A', 'FEVO'.
- ticket_type_label (str): human-readable ticket type. Values: {sample_values('ticket_type_label', 40)}
- is_student (bool): True if the ticket was a student ticket.
- sport (str): one of {sample_values('sport')}
- opponent (str, may be null): opposing team.
- event_note (str, may be null): promo/event note, e.g. 'Homecoming'.
- game_date (date): the game's calendar date.
- day_of_week (str): one of {sample_values('day_of_week')}
- scan_time (time): time of day the ticket was scanned at the gate.
- source_sheet (str): internal traceability, ignore for analysis.

Data covers the 2025-26 season (Sept 2025 - early Mar 2026). Every row is an
attended (scanned) ticket -- there is no no-show/unscanned data.
"""


def _cache_key(question: str) -> str:
    return f"{CLAUDE_MODEL}::{question.strip().lower()}"


def _load_cache() -> dict:
    if CACHE_PATH.exists():
        return json.loads(CACHE_PATH.read_text())
    return {}


def _save_cache(cache: dict) -> None:
    CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    CACHE_PATH.write_text(json.dumps(cache, indent=2))


def _log_call(question: str, usage, cached: bool) -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    pricing = next(
        (p for name, p in MODEL_PRICING.items() if CLAUDE_MODEL.startswith(name)),
        {"input": 0, "output": 0},
    )
    if cached or usage is None:
        cost = 0.0
        input_tokens = output_tokens = 0
    else:
        input_tokens = usage.input_tokens
        output_tokens = usage.output_tokens
        cost = (input_tokens / 1_000_000) * pricing["input"] + (
            output_tokens / 1_000_000
        ) * pricing["output"]
    entry = {
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "question": question,
        "model": CLAUDE_MODEL,
        "cached": cached,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "estimated_cost_usd": round(cost, 6),
    }
    with LOG_PATH.open("a") as f:
        f.write(json.dumps(entry) + "\n")
    tag = "CACHE HIT" if cached else "API CALL"
    print(f"[{tag}] {question!r} -> tokens in={input_tokens} out={output_tokens} est_cost=${cost:.5f}")


def get_query_spec(question: str, schema_description: str) -> dict:
    """Returns {pandas_code, result_label, chart_type} for a question, using
    cache first, then the live API unless OFFLINE_MODE is set."""
    cache = _load_cache()
    key = _cache_key(question)

    # Entries cached before axis labels existed are refreshed live (offline mode
    # still serves them, falling back to derived labels).
    if key in cache and (OFFLINE_MODE or "y_axis_label" in cache[key]):
        _log_call(question, None, cached=True)
        return cache[key]

    if OFFLINE_MODE:
        raise RuntimeError(
            f"OFFLINE_MODE is on and no cached answer exists for {question!r}. "
            "Turn off OFFLINE_MODE to call the live API, or use one of the "
            "pre-cached example questions."
        )

    if not ANTHROPIC_API_KEY:
        raise RuntimeError("ANTHROPIC_API_KEY is not set. Copy .env.example to .env and fill it in.")

    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
    response = client.messages.create(
        model=CLAUDE_MODEL,
        max_tokens=MAX_TOKENS,
        system=(
            "You translate a ticketing-office employee's plain-English question "
            "into a short pandas snippet against the DataFrame described below. "
            "Only use the columns described. Keep the snippet minimal -- a few "
            "lines at most. Do not import anything; `pd` and `df` are already "
            "available.\n\n" + schema_description
        ),
        messages=[{"role": "user", "content": question}],
        output_config={"format": {"type": "json_schema", "schema": QUERY_RESULT_SCHEMA}},
    )
    text = next(b.text for b in response.content if b.type == "text")
    spec = json.loads(text)

    cache[key] = spec
    _save_cache(cache)
    _log_call(question, response.usage, cached=False)
    return spec


def execute_query(df: pd.DataFrame, pandas_code: str):
    if FORBIDDEN_PATTERNS.search(pandas_code):
        raise ValueError(f"Generated code contains a disallowed pattern, refusing to run:\n{pandas_code}")

    local_vars = {"df": df, "pd": pd}
    global_vars = {"__builtins__": SAFE_BUILTINS}
    exec(pandas_code, global_vars, local_vars)  # noqa: S102 -- sandboxed, see FORBIDDEN_PATTERNS + SAFE_BUILTINS

    if "result" not in local_vars:
        raise ValueError(f"Generated code did not produce a `result` variable:\n{pandas_code}")
    return local_vars["result"]


def _format_value(v):
    if isinstance(v, float):
        return f"{v:,.1f}" if not v.is_integer() else f"{int(v):,}"
    if isinstance(v, (date, dt_time)):
        return str(v)
    return f"{v:,}" if isinstance(v, int) else str(v)


def _lead_in(y_label: str) -> str:
    label = y_label.strip()
    return label if label[:2].isupper() else label[:1].lower() + label[1:]


def format_answer(result_label: str, result, chart_type: str = "bar", y_label: str | None = None) -> str:
    """One short sentence; the chart carries the full data."""
    series = extract_series(result)
    if series is None:
        return f"{result_label}: {_format_value(result)}"

    cats, vals, _, value_col = series
    y_label = y_label or _fallback_y_label(value_col)
    suffix = "%" if "%" in y_label or "percent" in y_label.lower() else ""
    fmt = lambda v: f"{_format_value(v)}{suffix}"

    if len(cats) == 1:
        return f"{cats[0]}: {fmt(vals[0])} ({_lead_in(y_label)})."

    order = sorted(range(len(cats)), key=lambda i: vals[i], reverse=True)
    first, second, last = order[0], order[1], order[-1]

    if chart_type == "line":
        return (
            f"{y_label} peaks at {fmt(vals[first])} on {cats[first]} "
            f"and is lowest at {fmt(vals[last])} on {cats[last]}."
        )
    return (
        f"By {_lead_in(y_label)}, {cats[first]} leads with {fmt(vals[first])}, "
        f"followed by {cats[second]} with {fmt(vals[second])}."
    )


def answer_question(df: pd.DataFrame, question: str) -> dict:
    schema_description = build_schema_description(df)
    spec = get_query_spec(question, schema_description)
    result = execute_query(df, spec["pandas_code"])
    answer_text = format_answer(spec["result_label"], result, spec["chart_type"], spec.get("y_axis_label"))
    return {
        "question": question,
        "answer": answer_text,
        "result": result,
        "result_label": spec["result_label"],
        "chart_type": spec["chart_type"],
        "x_axis_label": spec.get("x_axis_label"),
        "y_axis_label": spec.get("y_axis_label"),
        "pandas_code": spec["pandas_code"],
    }
