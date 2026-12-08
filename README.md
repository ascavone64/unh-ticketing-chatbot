# UNH Athletics Ticketing Chatbot

Ask a plain-English question about ticketing and attendance data, like "How did Friday vs. Saturday attendance compare for Men's Hockey?", and get a one-sentence answer, a chart, and the exact query that produced it.

I built it as a proof of concept for the UNH Athletics ticketing office. Their scanning export is 68 separate Excel sheets, one per game, so every question meant building a new pivot table by hand.

![An answer with its chart and the generated query](docs/screenshots/answer.png)

> **This repo runs on synthetic sample data.** The real export belongs to UNH Athletics and contains person-level attendance records, so it is not included. `scripts/make_sample_data.py` generates a fake workbook in the same format: invented fans, opponents and crowd sizes.

## How it works

1. **Consolidate.** `src/data_loader.py` merges every per-game sheet into one table (84,399 scans from 68 sheets in the real export). It adds sport, opponent, day of week, a readable ticket type and a student flag.
2. **Translate.** The question goes to Claude Haiku along with a description of the table's columns. Claude returns a small JSON spec: a few lines of pandas, a label, and a chart type. **Claude never sees a single ticket row.**
3. **Run locally.** The pandas code runs on your machine against the table, with only basic Python built-ins available and a block on imports, file access and other risky calls.
4. **Show it.** `src/chart_builder.py` draws the chart with Plotly. A "Data & query" panel shows the result table and the code, so anyone can check the answer.

![Home screen with example questions](docs/screenshots/home.png)

## Decisions worth noting

- **Privacy first.** The real export had names, emails and customer IDs on every row. `scripts/anonymize_workbook.py` replaces each person with a consistent label (`Name 1`, `Name 2`, ...) and drops IDs, barcodes and emails before the app ever loads the data. Combined with schema-only prompts, no personal data reaches the API.
- **Confirmed, not guessed.** Ticket types arrive as 34 cryptic codes. Several start with `ST` and look like student tickets but aren't (`STR` is a season ticket renewal, `STEVC` is a suite). I confirmed the mapping with the ticketing office: only `ST` counts as a student ticket. It lives in an editable CSV, `data/price_type_codes.csv`.
- **Fail loudly.** If the data contains a ticket code or sport code the mapping doesn't know, the loader stops with an error instead of quietly miscounting.
- **Honest about the data's limits.** The export only contains scanned tickets, so no-show rates can't be computed. Asked about them, the chatbot says so instead of inventing a number.
- **Cheap by design.** One API call per new question, at about 1,100 tokens in and 100 out, or roughly **$0.002 per question** on Haiku. Answers are cached by question, `OFFLINE_MODE` answers only from the cache, and every live call logs its token count and estimated cost.

The restricted code runner is a reasonable safeguard for a single-user local demo. It is not a hardened sandbox for running untrusted code on a server.

## Run it

Requires Python 3.11+. On Windows use `py`; on Mac/Linux use `python3`.

```
py -m pip install -r requirements.txt
py scripts/make_sample_data.py
copy .env.example .env          # Mac/Linux: cp .env.example .env
py -m streamlit run app.py
```

**No API key?** Set `OFFLINE_MODE=true` in `.env`. The six example questions still work, because their queries are cached in `cache/query_cache.json`.

**With a key**, add `ANTHROPIC_API_KEY` to `.env` and ask anything. Set a spending limit in the Anthropic Console as a backstop.

## Configuration (`.env`)

| Variable | What it does | Default |
|---|---|---|
| `ANTHROPIC_API_KEY` | Your Anthropic API key | required unless offline |
| `CLAUDE_MODEL` | Model that writes the queries | `claude-haiku-4-5` |
| `OFFLINE_MODE` | `true` answers from cache only, never calls the API | `false` |
| `DATA_FILE` | Workbook to load | `data/sample_workbook.xlsx` |

To use a real export, run it through `scripts/anonymize_workbook.py` first, then point `DATA_FILE` at the anonymized copy. `.gitignore` blocks ticketing workbooks and the cached tables from ever being committed.

## Project layout

```
app.py                       Streamlit chat UI
src/
  config.py                  Settings from .env, model pricing
  data_loader.py             Merges per-game sheets into one table
  query_engine.py            Claude call, cache, restricted execution, answer text
  chart_builder.py           Plotly charts in the app's theme
  example_questions.py       The six demo questions
scripts/
  make_sample_data.py        Generates the synthetic sample workbook
  anonymize_workbook.py      Strips personal data from a real export
  precache_examples.py       Caches the example questions before a live demo
data/price_type_codes.csv    Ticket code -> label and student flag
cache/query_cache.json       Cached query specs for the example questions
PROJECT.md                   Full build notes: data findings and decisions
```

Built with Claude Code.
