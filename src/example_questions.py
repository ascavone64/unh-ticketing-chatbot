"""Pre-loaded example questions for the demo, covering the analysis types the
ticketing office already does manually. Shared between the Streamlit app
(as clickable suggestions) and the pre-caching script (scripts/precache_
examples.py), so the live demo doesn't depend on a fresh API call succeeding.
"""

EXAMPLE_QUESTIONS = [
    "How does total attendance compare across each sport this season?",
    "What percentage of attendees are students vs. non-students overall?",
    "Break down attendance by ticket type.",
    "How did Friday vs. Saturday attendance compare for Men's Hockey?",
    "Show the trend of student attendance share across the season for Men's Hockey.",
    "Who are the top 10 most loyal fans by number of distinct games attended?",
]
