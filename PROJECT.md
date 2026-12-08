# UNH Athletics Ticketing Chatbot Demo

## Brief

Working proof-of-concept for the UNH Athletics ticketing office: a chatbot
that answers plain-English questions about ticketing/attendance data
(attendance by sport, student vs. non-student splits, ticket type breakdown,
day-of-week patterns, fan loyalty/leaderboards) instantly, instead of
rebuilding pivot tables in Excel each time. This is a live demo / proof of
concept, not a finished product.

Sports the office covers day-to-day: Men's Hockey, Women's Hockey, Football,
Basketball (M/W), Soccer, Volleyball, Gymnastics, Women's Lacrosse.

## The Source Data

**File:** `UNH Tix AI Project.xlsx` (in project root, 6.8MB) — a Ticketmaster/
Paciolan-style "scanning report" export.

**Structure:** 68 sheets, one per individual game/event. Sheet names are
date-based (e.g. `"3.7 Scanning Report with emails"`), not sport-based —
sport/opponent live inside the sheet as data, not in the sheet name. A few
dates have 2-3 sheets (Excel auto-suffixed `(2)`, `(3)`) because multiple
events happened on the same calendar day (e.g. 2/21 had a men's basketball
game, a men's hockey game, and a women's hockey game). Verified these are
**not duplicates** — zero overlapping Bar Codes between same-date sheets.

**Schema consistency:** All 68 sheets share the exact same 13-column header,
in the same order, with no drift. This made consolidation straightforward.

```
Bar Code | Customer ID | Account Name | Event Code | Event Full Name |
Price Level Code | Price Type Code | Scan Date | Scan Response Code |
Scan Status | Scan Time | Scanned? | Email Address
```

**Row counts:** 84,399 total data rows across 68 sheets. Date range covered:
2025-09-02 through 2026-03-08 (fall 2025 - winter 2026, i.e. most of the
2025-26 season through early March).

**Canonical row = one scanned ticket at one gate, at one game.** `Scan Date`
is the game date (constant across a sheet); `Scan Time` is the actual gate
scan timestamp (useful for arrival-pattern questions). `Customer ID` is a
stable per-person identifier across events, which is what makes cross-game
loyalty/frequency analysis possible.

### Derived fields the consolidation step adds
- **Sport / Gender**: parsed from the `Event Code` prefix (`MH`=Men's Hockey,
  `WH`=Women's Hockey, `MB`=Men's Basketball, `WB`=Women's Basketball,
  `FB`=Football, `GY`=Gymnastics, `MS`=Men's Soccer), cross-checked against
  the human-readable `Event Full Name`.
- **Opponent**: parsed out of `Event Full Name` (text after "vs.").
- **Game Date / Day of Week**: from `Scan Date`.
- **Student flag**: derived from `Price Type Code` (see open question below
  — needs your confirmation on the code mapping).
- **Source sheet**: kept on every row for traceability/debugging.

### Findings to flag

1. **Attendance-only data, not sales data.** Every single row has
   `Scan Status = "Scanned"` and `Scanned? = "Yes"` — there are no
   not-scanned / no-show rows in this export. That means we can build strong
   attendance analysis (who showed up, when, in what mix) but **cannot**
   compute no-show rates or "tickets sold vs. tickets used," since sold-but-
   unscanned tickets aren't in this file. Flagging as a scope limitation,
   not something to silently paper over.

2. **Only 7 sport codes appear in this file**: Men's Hockey (53,556 rows),
   Football (18,287), Women's Hockey (4,110), Men's Basketball (3,493),
   Gymnastics (2,445), Women's Basketball (2,198), and one Men's Soccer
   playoff game (310). **Volleyball and Women's Lacrosse do not appear at
   all** — likely because Volleyball's fall season and Women's Lacrosse's
   spring season fall outside this export's Sept 2025-Mar 2026 window, or
   they were tracked in a separate report. The demo will only be able to
   speak to the sports actually present in this file.

3. **`Price Type Code` has ~35 distinct values** and there's no explicit
   student/non-student column — that split has to be inferred from the
   code. See open question below.

4. **PII is present on every row**: `Account Name` (real names),
   `Email Address`, and `Customer ID`. Per the brief's
   constraint, no chatbot answer, chart, or log will surface these — the
   consolidated table keeps them only as far as needed for aggregate counts
   (e.g. counting distinct `Customer ID`s for a leaderboard), and the
   loyalty/leaderboard feature will show counts/ranks, not names, unless you
   tell me otherwise (see open question below).

## Data Anonymization (supersedes the PII notes above)

Per the professor's guidance, the app now runs only on an anonymized copy,
`UNH Tix AI Project - Anonymized.xlsx`, created locally by
`scripts/anonymize_workbook.py` (nothing uploaded anywhere). Each person gets
one consistent "Name N" across all sheets (keyed on Customer ID), and Bar
Code, Customer ID and Email Address are removed. The consolidated table's
identifier column is `fan_label`. Caveat: "Name 2" (3,829 scans) is almost
certainly the box office account, so it will top any loyalty leaderboard;
consider excluding it. The original workbook and the .xps printout still
contain real PII and should stay out of shared folders.

## Public Repo and Sample Data

Neither workbook is in this repository. The real export belongs to UNH
Athletics, and even the anonymized copy is person-level attendance data.
`scripts/make_sample_data.py` generates `data/sample_workbook.xlsx`, a
synthetic workbook in the same format (invented fans, opponents and crowd
sizes), and the app loads it by default. Setting `DATA_FILE` in `.env` points
the app at the anonymized export locally.

## Architecture Decisions

- **Data layer: pandas DataFrame, not SQLite.** At ~84K rows, pandas held
  entirely in memory is simple, fast, and requires no schema/migration
  management. SQLite would add real value if this needed concurrent access,
  transactional writes, or dataset sizes that don't fit in memory — none of
  which apply to a single-user local demo. Tradeoff: pandas re-parses from a
  cached snapshot on each Streamlit run rather than querying a persistent
  DB file, but `st.cache_data` makes that a non-issue after first load. The
  consolidated table is also cached to disk as Parquet (`data/consolidated.
  parquet`) so we don't re-read the 6.8MB Excel file on every restart.
- **Claude's job is narrow and cheap.** Claude never sees raw ticket rows.
  Each question goes to Claude as a short prompt describing the DataFrame's
  columns/dtypes (schema only), and Claude returns a small structured
  query spec (e.g. group-by/filter/aggregate instructions) which is executed
  locally in pandas. Only the resulting small aggregate (a handful of rows/
  numbers) may optionally go back to Claude to phrase as a natural-language
  sentence.
- **Model:** Claude Haiku by default, set via `CLAUDE_MODEL` in `.env`, so
  it's a one-line change to upgrade to Sonnet if translation accuracy is
  insufficient.
- **Cost controls:** local JSON/SQLite cache keyed by normalized question
  text; an `OFFLINE_MODE` toggle for UI-only iteration using canned
  responses; low `max_tokens`; a single API call per question (no agentic
  loop); per-call usage logging to a local log file; example/demo questions
  pre-cached so the live presentation doesn't depend on a fresh API call.

## Confirmed Decisions

1. **Student/non-student code mapping — confirmed by the ticketing office.**
   Only **`ST` ("Student")** counts as a student ticket (15,966 of 84,399
   rows, ~19%). Notably, several codes that *look* student-related by prefix
   are not: `STR`/`STN`/`STC` are Season Ticket Renewal/New/Comp, `XSTR` is
   Season Ticket Renewal Transfer, `STEVC` is Suite/Victory Club, and `STM`
   is non-student — all "ST..." but unrelated to student status. Glad this
   was confirmed rather than guessed from the prefix. Full mapping with
   human-readable labels lives in `data/price_type_codes.csv` (34 codes,
   each tagged `is_student` True/False) and is loaded by the ingestion step.
2. **Leaderboard/loyalty PII handling — confirmed.** Anonymized only: ranks
   and attendance counts (e.g. "Fan #1: 14 games attended"), never real
   names, in any answer, chart, or log.
3. **"Loyalty points"**: there's no raw points column in this file — the
   proxy is attendance frequency (distinct games attended) per
   `Customer ID`. Treating this as acceptable for the demo since a real
   points program dataset isn't present here.

## Open Questions

None blocking at the moment.

## Build Status

All four pieces are built and working end-to-end (structure verified via
`streamlit.testing.v1.AppTest` — headless script execution, no visual
browser check performed yet):

- **Data layer** (`src/data_loader.py`): consolidates all 68 sheets into
  `data/consolidated.parquet`, adds `sport`, `opponent`, `event_note`,
  `game_date`, `day_of_week`, `ticket_type_label`, `is_student`; drops
  `account_name`/`email_address` at load time. Raises loudly on any
  unmapped ticket code or event-code prefix rather than silently
  mis-categorizing new data.
- **Query engine** (`src/query_engine.py`): one Claude Haiku call per new
  question (schema description + question in, a JSON `{pandas_code,
  result_label, chart_type}` spec out), executed locally in a
  restricted-builtins `exec()` sandbox (denylist regex + safe builtins
  subset — adequate defense-in-depth for a local single-user demo, not a
  hardened multi-tenant sandbox). Cache is a flat JSON file keyed by
  `model::normalized question text`; `OFFLINE_MODE` serves cache-only.
  Every live call logs question/tokens/estimated cost to
  `logs/api_usage.log` and stdout.
- **Chart builder** (`src/chart_builder.py`): Plotly, following the dataviz
  skill's rules — single-series bar/line charts use one flat hue (color
  never re-encodes what bar height already shows), pie slices use the
  full 8-color CVD-safe categorical order, always one axis (a second
  numeric column, if present, stays in the text answer rather than being
  forced onto a mismatched second scale).
- **Streamlit app** (`app.py`): chat-style UI, six pre-loaded example
  question buttons (`src/example_questions.py`), answer + chart + an
  expandable "show generated pandas code" panel per turn, graceful
  on-screen error messages (verified via `AppTest` with no API key
  configured — no crash, clean `st.error`).

**Not yet verified**: an actual live Claude API call (translation
accuracy, real cost per question) — blocked on `.env` / API key setup.
**Not yet done**: a real browser check of the rendered UI (only headless
`AppTest` so far) — should happen before the live demo.

## Follow-ups / Explicitly Out of Scope for the Demo

- No-show / tickets-sold-vs-scanned analysis (data doesn't support it).
- Volleyball and Women's Lacrosse (not present in this export).
- Handling additional seasons/years if more workbooks are added later —
  current ingestion assumes a single workbook, single season.

## Reminder

**Set a spending/usage limit on the Anthropic Console account** as a backstop
independent of anything built into this app's code.
