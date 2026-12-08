"""Consolidates the 68-sheet ticketing workbook into a single clean table.

Reads the workbook named by DATA_FILE in .env. By default that is the synthetic
sample from scripts/make_sample_data.py. Locally it can be the anonymized real
export from scripts/anonymize_workbook.py, where real names are already
replaced with consistent "Name N" labels and IDs, barcodes and emails are
removed, so no real identifiers reach this app.
"""

import re
from pathlib import Path

import pandas as pd

from config import DATA_FILE

PROJECT_ROOT = Path(__file__).resolve().parent.parent
WORKBOOK_PATH = DATA_FILE
PRICE_TYPE_MAP_PATH = PROJECT_ROOT / "data" / "price_type_codes.csv"
# One cache file per source workbook, so switching DATA_FILE never serves a
# stale table built from the other one.
CONSOLIDATED_PATH = PROJECT_ROOT / "data" / f"consolidated_{WORKBOOK_PATH.stem.replace(' ', '_')}.parquet"

# Event Code prefix -> display sport name (confirmed against Event Full Name
# text for every sheet during inspection).
SPORT_BY_EVENT_PREFIX = {
    "MH": "Men's Hockey",
    "WH": "Women's Hockey",
    "MB": "Men's Basketball",
    "WB": "Women's Basketball",
    "FB": "Football",
    "GY": "Women's Gymnastics",
    "MS": "Men's Soccer",
}

RAW_COLUMNS = [
    "fan_label", "event_code", "event_full_name", "price_level_code",
    "price_type_code", "scan_date", "scan_response_code", "scan_status",
    "scan_time", "scanned",
]


def _event_prefix(event_code: str) -> str:
    return "".join(ch for ch in str(event_code) if not ch.isdigit())


def _parse_opponent_and_note(event_full_name: str):
    """Splits 'UNH X vs. Y (Note)' into (opponent, note). Either may be None."""
    note = None
    text = event_full_name
    note_match = re.search(r"\(([^)]*)\)\s*$", text)
    if note_match:
        note = note_match.group(1)
        text = text[: note_match.start()].strip()

    vs_match = re.search(r"\bvs\.?\b", text, flags=re.IGNORECASE)
    if not vs_match:
        return None, note
    opponent = text[vs_match.end():].lstrip(". ").strip()
    return opponent or None, note


def load_price_type_map() -> pd.DataFrame:
    df = pd.read_csv(PRICE_TYPE_MAP_PATH)
    df["code"] = df["code"].str.strip().str.upper()
    return df


def build_consolidated_table() -> pd.DataFrame:
    if not WORKBOOK_PATH.exists():
        raise FileNotFoundError(
            f"No workbook at {WORKBOOK_PATH}. Run `py scripts/make_sample_data.py` to create "
            "the synthetic sample, or set DATA_FILE in .env to your own anonymized export."
        )
    sheets = pd.read_excel(WORKBOOK_PATH, sheet_name=None, engine="openpyxl")

    frames = []
    for sheet_name, sheet_df in sheets.items():
        sheet_df = sheet_df.copy()
        sheet_df.columns = RAW_COLUMNS
        sheet_df["source_sheet"] = sheet_name
        frames.append(sheet_df)

    df = pd.concat(frames, ignore_index=True)

    df["price_type_code"] = df["price_type_code"].astype(str).str.strip().str.upper()
    price_map = load_price_type_map()
    df = df.merge(
        price_map.rename(columns={"code": "price_type_code"}),
        on="price_type_code",
        how="left",
    )
    unmapped = df["label"].isna()
    if unmapped.any():
        unmapped_codes = sorted(df.loc[unmapped, "price_type_code"].unique())
        raise ValueError(
            f"Found Price Type Codes with no entry in {PRICE_TYPE_MAP_PATH.name}: "
            f"{unmapped_codes}. Add them before continuing."
        )
    df = df.rename(columns={"label": "ticket_type_label", "is_student": "is_student"})

    df["sport"] = df["event_code"].apply(_event_prefix).map(SPORT_BY_EVENT_PREFIX)
    unknown_sport = df["sport"].isna()
    if unknown_sport.any():
        unknown_prefixes = sorted(
            df.loc[unknown_sport, "event_code"].apply(_event_prefix).unique()
        )
        raise ValueError(
            f"Found Event Code prefixes with no sport mapping: {unknown_prefixes}. "
            "Add them to SPORT_BY_EVENT_PREFIX before continuing."
        )

    parsed = df["event_full_name"].apply(_parse_opponent_and_note)
    df["opponent"] = parsed.apply(lambda t: t[0])
    df["event_note"] = parsed.apply(lambda t: t[1])

    df["game_date"] = pd.to_datetime(df["scan_date"]).dt.date
    df["day_of_week"] = pd.to_datetime(df["scan_date"]).dt.day_name()

    df = df.drop(columns=["scan_date", "scan_response_code", "scan_status", "scanned"])

    return df


def save_consolidated_table(df: pd.DataFrame) -> None:
    CONSOLIDATED_PATH.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(CONSOLIDATED_PATH, index=False)


def load_consolidated_table(force_rebuild: bool = False) -> pd.DataFrame:
    if not force_rebuild and CONSOLIDATED_PATH.exists():
        return pd.read_parquet(CONSOLIDATED_PATH)
    df = build_consolidated_table()
    save_consolidated_table(df)
    return df


if __name__ == "__main__":
    table = load_consolidated_table(force_rebuild=True)
    print(f"Consolidated table: {len(table)} rows, {len(table.columns)} columns")
    print(table.columns.tolist())
    print()
    print(table.head(10))
    print()
    print("Sport breakdown:")
    print(table["sport"].value_counts())
    print()
    print("Student vs non-student:")
    print(table["is_student"].value_counts())
    print()
    print(f"Distinct fans: {table['fan_label'].nunique()}")
    print(f"Saved to {CONSOLIDATED_PATH}")
