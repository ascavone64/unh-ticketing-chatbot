import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

import streamlit as st

from chart_builder import build_chart, to_table
from config import CLAUDE_MODEL, OFFLINE_MODE, USING_SAMPLE_DATA
from data_loader import load_consolidated_table
from example_questions import EXAMPLE_QUESTIONS
from query_engine import answer_question

BOT_AVATAR = "🏒"

st.set_page_config(page_title="UNH Athletics Ticketing Chatbot (Demo)", page_icon=BOT_AVATAR, layout="wide")


@st.cache_data
def get_data():
    return load_consolidated_table()


def render_answer(turn: dict) -> None:
    st.write(turn["answer"])
    if turn["chart"] is not None:
        # theme=None keeps our dark chart styling instead of Streamlit's override.
        st.plotly_chart(
            turn["chart"], width="stretch", theme=None,
            config={"displayModeBar": False},
        )
    with st.expander("Data & query"):
        if turn["table"] is not None:
            st.dataframe(turn["table"], width="stretch", hide_index=True)
        st.code(turn["pandas_code"], language="python")


df = get_data()

st.title(f"{BOT_AVATAR} UNH Athletics Ticketing Chatbot — Demo")
st.caption(
    f"Model: `{CLAUDE_MODEL}` · "
    f"{'Offline mode (cache-only)' if OFFLINE_MODE else 'Live API mode'} · "
    f"{len(df):,} scanned tickets across {df['game_date'].nunique()} games, 2025-26 season"
)
if USING_SAMPLE_DATA:
    st.info(
        "Running on synthetic sample data: invented fans, opponents and crowd sizes "
        "in the same format as the real export. The numbers are not real UNH attendance.",
        icon="ℹ️",
    )
else:
    st.info(
        "Proof-of-concept demo built on anonymized data — fans appear only as "
        "placeholder labels (Name 1, Name 2, ...).",
        icon="ℹ️",
    )

if "history" not in st.session_state:
    st.session_state.history = []

st.markdown("**Try an example question:**")
cols = st.columns(3)
for i, q in enumerate(EXAMPLE_QUESTIONS):
    if cols[i % 3].button(q, width="stretch", key=f"example_{i}"):
        st.session_state.pending_question = q

for turn in st.session_state.history:
    with st.chat_message("user", avatar="🎟️"):
        st.write(turn["question"])
    with st.chat_message("assistant", avatar=BOT_AVATAR):
        render_answer(turn)

typed_question = st.chat_input(
    "Ask about attendance, ticket types, students vs. non-students, day-of-week patterns, loyalty..."
)
question = st.session_state.pop("pending_question", None) or typed_question

if question:
    with st.chat_message("user", avatar="🎟️"):
        st.write(question)
    with st.chat_message("assistant", avatar=BOT_AVATAR):
        with st.spinner("Thinking..."):
            try:
                result = answer_question(df, question)
                chart = build_chart(
                    result["result"], result["chart_type"], result["result_label"],
                    result["x_axis_label"], result["y_axis_label"],
                )
                turn = {
                    "question": question,
                    "answer": result["answer"],
                    "chart": chart,
                    "table": to_table(result["result"]),
                    "pandas_code": result["pandas_code"],
                }
            except Exception as e:
                st.error(f"Couldn't answer that: {e}")
                turn = None

        if turn:
            render_answer(turn)
            st.session_state.history.append(turn)
