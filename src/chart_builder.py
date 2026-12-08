"""Builds Plotly charts that match the app theme (.streamlit/config.toml).

Design rules (dataviz skill): one axis only; single-series bar/line charts use
one flat hue; pie slices use the fixed categorical order; thin marks, recessive
grid/axes, and only the insight-carrying value is labeled directly (the rest
are available on hover and in the text answer).
"""

import tomllib
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go

_CONFIG = Path(__file__).resolve().parent.parent / ".streamlit" / "config.toml"
_THEME = tomllib.loads(_CONFIG.read_text(encoding="utf-8")).get("theme", {})

SURFACE = _THEME.get("backgroundColor", "#07173A")
HOVER_SURFACE = _THEME.get("secondaryBackgroundColor", "#0E2A63")
INK = _THEME.get("textColor", "#FFFFFF")
INK_SECONDARY = "#C5CFE3"
GRID = "rgba(255,255,255,0.07)"
AXIS_LINE = "rgba(255,255,255,0.20)"
FONT_FAMILY = "Source Sans, system-ui, -apple-system, 'Segoe UI', sans-serif"

# Dark-mode categorical steps from the dataviz palette (fixed order, never cycled).
CATEGORICAL = ["#3987e5", "#d95926", "#199e70", "#c98500", "#d55181", "#008300", "#9085e9", "#e66767"]
MARK = CATEGORICAL[0]

RAW_VALUE_COLUMNS = {"game_date", "event_code", "fan_label", "bar_code", "count"}
COLUMN_LABELS = {
    "fan_label": "Fan",
    "day_of_week": "Day of week",
    "ticket_type_label": "Ticket type",
    "game_date": "Game date",
    "is_student": "Student",
}


def _to_frame(result):
    if isinstance(result, pd.DataFrame):
        return result if isinstance(result.index, pd.RangeIndex) else result.reset_index()
    if isinstance(result, pd.Series):
        frame = result.reset_index()
        frame.columns = [result.index.name or "category", result.name or "value"]
        return frame
    return None


def to_table(result):
    return _to_frame(result)


def extract_series(result):
    """Returns (categories, values, category_column, value_column) or None."""
    df = _to_frame(result)
    if df is None or df.empty or len(df.columns) < 2:
        return None
    cat_col = df.columns[0]
    numeric_cols = [c for c in df.columns[1:] if pd.api.types.is_numeric_dtype(df[c])]
    if not numeric_cols:
        return None
    value_col = numeric_cols[0]
    return df[cat_col].astype(str).tolist(), df[value_col].tolist(), cat_col, value_col


def _prettify(column: str) -> str:
    name = str(column).replace("_", " ").strip()
    return name[:1].upper() + name[1:]


def _fallback_x_label(column: str) -> str:
    return COLUMN_LABELS.get(str(column), _prettify(column))


def _fallback_y_label(column: str) -> str:
    return "Count" if str(column) in RAW_VALUE_COLUMNS else COLUMN_LABELS.get(str(column), _prettify(column))


def _fmt(value) -> str:
    if isinstance(value, float) and not value.is_integer():
        return f"{value:,.1f}"
    return f"{int(value):,}"


CHAR_PX = 7.0  # approximate width of a 12px label character
TITLE_BAND_PX = 34  # room for an axis title beside its tick labels


def _label_px(labels, minimum: int, maximum: int) -> int:
    """Pixels needed for the widest label, for margins beside vertical text."""
    widest = max((len(str(v)) for v in labels), default=0)
    return int(min(max(widest * CHAR_PX + 18, minimum), maximum))


def _tick_row_px(labels) -> int:
    """Height for a row of horizontal tick labels, allowing for Plotly angling
    long ones rather than drawing them flat."""
    widest = max((len(str(v)) for v in labels), default=0)
    return 58 if widest <= 12 else 96


def _axis(title: str, values=None, **extra) -> dict:
    """Axis styling. automargin stays OFF: Streamlit restyles SVG text after
    Plotly measures it, so auto-computed margins come back stale and clip the
    labels. Margins are computed explicitly from label length instead.
    """
    axis = dict(
        title=dict(text=title, font=dict(color=INK_SECONDARY, size=13), standoff=14),
        tickfont=dict(color=INK_SECONDARY, size=12),
        automargin=False,
        gridcolor=GRID,
        linecolor=AXIS_LINE,
        zeroline=False,
        **extra,
    )
    if values is not None and all(float(v).is_integer() for v in values):
        axis["tickformat"] = ",d"
    return axis


def _base_layout(title: str, height: int, margin_l: int = 72, margin_b: int = 76) -> dict:
    return dict(
        title=dict(text=title, x=0, xanchor="left", font=dict(color=INK, size=17, family=FONT_FAMILY)),
        paper_bgcolor=SURFACE,
        plot_bgcolor=SURFACE,
        font=dict(color=INK_SECONDARY, family=FONT_FAMILY),
        margin=dict(l=margin_l, r=64, t=68, b=margin_b),
        height=height,
        showlegend=False,
        hoverlabel=dict(bgcolor=HOVER_SURFACE, bordercolor=AXIS_LINE, font=dict(color=INK, family=FONT_FAMILY)),
    )


def build_chart(result, chart_type: str, title: str, x_label: str | None = None, y_label: str | None = None):
    if chart_type == "none":
        return None
    extracted = extract_series(result)
    if extracted is None:
        return None
    categories, values, cat_col, value_col = extracted
    x_label = x_label or _fallback_x_label(cat_col)
    y_label = y_label or _fallback_y_label(value_col)
    n = len(categories)
    top = max(range(n), key=lambda i: values[i])

    fig = go.Figure()

    if chart_type == "pie":
        cats, vals = categories[:8], values[:8]
        if n > 8:
            cats.append("Other")
            vals.append(sum(values[8:]))
        fig.add_trace(go.Pie(
            labels=cats, values=vals, hole=0.55, sort=False,
            marker=dict(colors=CATEGORICAL[: len(cats)], line=dict(color=SURFACE, width=3)),
            textinfo="percent", textposition="outside",
            textfont=dict(color=INK, size=13),
            hovertemplate="%{label}<br>%{value:,} (%{percent})<extra></extra>",
        ))
        layout = _base_layout(title, 400)
        layout.update(showlegend=True, legend=dict(font=dict(color=INK_SECONDARY, size=12)))
        fig.update_layout(**layout)
        return fig

    peak_text = [_fmt(v) if i == top else "" for i, v in enumerate(values)]

    if chart_type == "line":
        fig.add_trace(go.Scatter(
            x=categories, y=values, mode="lines+markers+text",
            line=dict(color=MARK, width=2),
            marker=dict(size=8 if n <= 20 else 0, color=MARK, line=dict(color=SURFACE, width=2)),
            text=peak_text, textposition="top center",
            textfont=dict(color=INK, size=13),
            cliponaxis=False,
            hovertemplate="%{x}<br>%{y:,}<extra></extra>",
        ))
        step = max(1, n // 8)
        ticks = categories[::step]
        layout = _base_layout(
            title, 400,
            margin_l=_label_px(values, 64, 120) + TITLE_BAND_PX,
            margin_b=_tick_row_px(ticks),
        )
        layout["xaxis"] = _axis(x_label, type="category", tickmode="array",
                                tickvals=ticks, showgrid=False)
        layout["yaxis"] = _axis(y_label, values, rangemode="tozero")
        fig.update_layout(**layout)
        return fig

    if n > 8:
        fig.add_trace(go.Bar(
            y=categories, x=values, orientation="h", width=0.5,
            marker=dict(color=MARK), text=peak_text, textposition="outside",
            textfont=dict(color=INK, size=13), cliponaxis=False,
            hovertemplate="%{y}<br>%{x:,}<extra></extra>",
        ))
        layout = _base_layout(
            title, 110 + 34 * n,
            margin_l=_label_px(categories, 96, 260) + TITLE_BAND_PX,
        )
        layout["yaxis"] = _axis(x_label, autorange="reversed", showgrid=False)
        layout["xaxis"] = _axis(y_label, values)
    else:
        fig.add_trace(go.Bar(
            x=categories, y=values, width=0.2 if n <= 4 else 0.34,
            marker=dict(color=MARK), text=peak_text, textposition="outside",
            textfont=dict(color=INK, size=13), cliponaxis=False,
            hovertemplate="%{x}<br>%{y:,}<extra></extra>",
        ))
        layout = _base_layout(
            title, 400,
            margin_l=_label_px(values, 64, 120) + TITLE_BAND_PX,
            margin_b=_tick_row_px(categories),
        )
        layout["xaxis"] = _axis(x_label, showgrid=False)
        layout["yaxis"] = _axis(y_label, values)
    layout["barcornerradius"] = 6
    fig.update_layout(**layout)
    return fig
