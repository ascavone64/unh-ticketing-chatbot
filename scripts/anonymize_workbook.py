"""Creates an anonymized copy of the ticketing workbook.

- Every person gets one consistent placeholder ("Name 1", "Name 2", ...) across
  all sheets, keyed on Customer ID (falling back to the name if the ID is blank),
  so repeat attendees stay linkable without being identifiable.
- Drops Bar Code, Customer ID and Email Address entirely.

Usage: py scripts/anonymize_workbook.py
"""

from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "UNH Tix AI Project.xlsx"
OUTPUT = ROOT / "UNH Tix AI Project - Anonymized.xlsx"

DROP_COLUMNS = ["Bar Code", "Customer ID", "Email Address"]


def main() -> None:
    sheets = pd.read_excel(SOURCE, sheet_name=None, engine="openpyxl")

    name_by_key: dict = {}

    def placeholder(customer_id, account_name) -> str:
        key = customer_id if pd.notna(customer_id) else f"name::{account_name}"
        if key not in name_by_key:
            name_by_key[key] = f"Name {len(name_by_key) + 1}"
        return name_by_key[key]

    with pd.ExcelWriter(OUTPUT, engine="openpyxl") as writer:
        for sheet_name, df in sheets.items():
            df = df.copy()
            df["Account Name"] = [
                placeholder(cid, nm) for cid, nm in zip(df["Customer ID"], df["Account Name"])
            ]
            df = df.drop(columns=DROP_COLUMNS)
            df.to_excel(writer, sheet_name=sheet_name, index=False)

    total_rows = sum(len(d) for d in sheets.values())
    print(f"Wrote {OUTPUT.name}: {len(sheets)} sheets, {total_rows} rows, {len(name_by_key)} distinct people.")


if __name__ == "__main__":
    main()
