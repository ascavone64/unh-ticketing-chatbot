"""Generates a synthetic sample workbook so anyone can run the app.

The real UNH Athletics export is not in this repo: it belongs to the athletics
department and holds person-level attendance records. This script builds a
fake workbook with the same layout (one sheet per game, same 10 columns as the
anonymized export), so data_loader.py, the query engine and the charts all run
unchanged.

Everything here is invented: fans, opponents, crowd sizes, ticket mixes and
scan times. The numbers say nothing about real UNH attendance.

Usage: py scripts/make_sample_data.py
Output: data/sample_workbook.xlsx (fixed random seed, so it is reproducible)
"""

from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "data" / "sample_workbook.xlsx"
PRICE_CODES = ROOT / "data" / "price_type_codes.csv"

rng = np.random.default_rng(2026)

# sport: (event-code prefix, games, typical crowd, game-days, start hour, price levels)
SPORTS = {
    "Men's Hockey":       ("MH", 14, 900, ["Friday", "Saturday"], 19, [1, 2, 3, 4, 5]),
    "Football":           ("FB", 5, 1400, ["Saturday"], 13, [1, 2, 3, 4, 5, 6, 7]),
    "Women's Hockey":     ("WH", 12, 120, ["Friday", "Saturday", "Sunday"], 14, [1, 2]),
    "Men's Basketball":   ("MB", 10, 150, ["Wednesday", "Saturday"], 19, [1, 2]),
    "Women's Basketball": ("WB", 10, 100, ["Thursday", "Sunday"], 14, [1, 2]),
    "Women's Gymnastics": ("GY", 5, 220, ["Saturday", "Sunday"], 13, [1]),
}

# Fictional opponents, so nobody mistakes sample numbers for a real game.
OPPONENTS = [
    "Northfield", "Granite Ridge", "Lakeshore State", "Pine Valley", "Coastal Tech",
    "Hartwell", "Summit College", "Brookline A&M", "Eastport", "Millbrook",
]
EVENT_NOTES = ["Homecoming", "Family Weekend", "Alumni Day", "Rivalry Night"]

# Ticket mix for non-students (codes from data/price_type_codes.csv).
NON_STUDENT_MIX = {
    "A": 0.30, "STR": 0.18, "AYS": 0.11, "CH": 0.08, "XSTR": 0.07, "STN": 0.06,
    "WSPC": 0.05, "FEVO": 0.04, "DOGA": 0.04, "GR1": 0.03, "CV": 0.02, "FS": 0.02,
}

SEASON_START = date(2025, 9, 6)
SEASON_END = date(2026, 3, 7)
N_FANS = 4000
STUDENT_SHARE_OF_FANS = 0.35


def season_dates(days: list[str], n: int) -> list[date]:
    candidates = []
    d = SEASON_START
    while d <= SEASON_END:
        if d.strftime("%A") in days:
            candidates.append(d)
        d += timedelta(days=1)
    picks = rng.choice(len(candidates), size=min(n, len(candidates)), replace=False)
    return sorted(candidates[i] for i in picks)


def main() -> None:
    known_codes = set(pd.read_csv(PRICE_CODES)["code"].str.strip().str.upper())
    missing = set(NON_STUDENT_MIX) - known_codes
    if missing:
        raise ValueError(f"Sample ticket codes missing from price_type_codes.csv: {missing}")

    # A fixed pool of fake fans. Some are students; a few are "regulars" who
    # come to many games, which gives the loyalty questions something to find.
    fan_ids = np.arange(1, N_FANS + 1)
    is_student_fan = rng.random(N_FANS) < STUDENT_SHARE_OF_FANS
    loyalty = rng.pareto(2.5, N_FANS) + 0.3
    loyalty = loyalty / loyalty.sum()

    codes = list(NON_STUDENT_MIX)
    weights = np.array(list(NON_STUDENT_MIX.values()))
    weights = weights / weights.sum()

    sheets: dict[str, pd.DataFrame] = {}
    used_names: dict[str, int] = {}

    for sport, (prefix, n_games, crowd, days, hour, levels) in SPORTS.items():
        for game_no, game_date in enumerate(season_dates(days, n_games), start=1):
            size = max(30, int(rng.normal(crowd, crowd * 0.25)))
            fans = rng.choice(fan_ids, size=size, replace=False, p=loyalty)
            opponent = OPPONENTS[rng.integers(len(OPPONENTS))]
            note = f" ({EVENT_NOTES[rng.integers(len(EVENT_NOTES))]})" if rng.random() < 0.15 else ""
            kickoff = datetime.combine(game_date, datetime.min.time()) + timedelta(hours=hour)

            rows = []
            for fan in fans:
                student = is_student_fan[fan - 1]
                code = "ST" if student else codes[rng.choice(len(codes), p=weights)]
                minutes_before = rng.gamma(2.0, 12.0)  # most arrive in the last half hour
                scan = kickoff - timedelta(minutes=float(minutes_before))
                rows.append({
                    "Account Name": f"Name {fan}",
                    "Event Code": f"{prefix}{game_no}",
                    "Event Full Name": f"UNH {sport} vs. {opponent}{note}",
                    "Price Level Code": int(rng.choice(levels)),
                    "Price Type Code": code,
                    "Scan Date": pd.Timestamp(game_date),
                    "Scan Response Code": 0,
                    "Scan Status": "Scanned",
                    "Scan Time": scan.strftime("%H:%M:%S"),
                    "Scanned?": "Yes",
                })

            # Same naming pattern as the real export: one sheet per game, named
            # by date, with (2), (3) when several games share a date.
            base = f"{game_date.month}.{game_date.day} Scanning Report"
            used_names[base] = used_names.get(base, 0) + 1
            name = base if used_names[base] == 1 else f"{base} ({used_names[base]})"
            sheets[name] = pd.DataFrame(rows)

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(OUTPUT, engine="openpyxl") as writer:
        for name, df in sorted(sheets.items(), key=lambda kv: kv[1]["Scan Date"].iloc[0]):
            df.to_excel(writer, sheet_name=name, index=False)

    total = sum(len(d) for d in sheets.values())
    print(f"Wrote {OUTPUT.relative_to(ROOT)}: {len(sheets)} games, {total:,} scanned tickets (all synthetic).")


if __name__ == "__main__":
    main()
