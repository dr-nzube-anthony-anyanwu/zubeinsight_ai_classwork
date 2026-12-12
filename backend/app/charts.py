"""Chart renderers for the Visualization Agent.

Both renderers draw the same prepared chart_data. Neither one recalculates
totals or chooses its own histogram bins.
"""
import html
import textwrap
from io import BytesIO

import matplotlib

matplotlib.use("Agg")

import pandas as pd
import plotly.graph_objects as go
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.ticker import FuncFormatter, MaxNLocator


NAVY = "#0A2540"
TEAL = "#008C99"
BLUE = "#3A86FF"
BACKGROUND = "#F5F7FA"
MUTED = "#5B6B7F"
FONT = "Segoe UI, Arial, sans-serif"


def number(value) -> str:
    if float(value).is_integer():
        return f"{value:,.0f}"

    return f"{value:,.2f}"


def lines(text: str, width: int) -> list:
    return textwrap.wrap(str(text), width) or [""]


# Dataset text is data, never markup. Matplotlib treats "$" as maths and
# Plotly reads HTML-like tags, so each renderer escapes its own way.

def mpl_text(text: str, width: int = 40) -> str:
    return "\n".join(
        line.replace("$", r"\$") for line in lines(text, width)
    )


def web_text(text: str, width: int = 40) -> str:
    return "<br>".join(html.escape(line) for line in lines(text, width))


def bar_height(chart: dict) -> float:
    return max(4.5, 1.5 + 0.45 * len(chart["labels"]))


def render_png(chart: dict) -> bytes:
    kind = chart["chart_type"]
    labels = chart["labels"]
    values = chart["values"]
    thousands = FuncFormatter(lambda value, _: number(value))

    height = bar_height(chart) if kind == "bar" else 5
    figure = Figure(
        figsize=(9, height),
        layout="constrained",
        facecolor=BACKGROUND,
    )
    FigureCanvasAgg(figure)
    axis = figure.subplots()
    axis.set_facecolor("white")

    if kind == "bar":
        positions = range(len(labels))
        axis.barh(positions, values, color=TEAL)
        axis.set_yticks(positions, [mpl_text(label, 30) for label in labels])
        axis.invert_yaxis()
        axis.xaxis.set_major_formatter(thousands)
        axis.set_xlabel(mpl_text(chart["value_axis"], 70))
        axis.set_ylabel(mpl_text(chart["label_axis"], 40))
        axis.grid(axis="x", alpha=0.25, color=NAVY)

    elif kind == "line":
        # Space months by calendar position so a gap stays visible.
        positions = [pd.Period(label, "M").ordinal for label in labels]
        axis.plot(
            positions,
            values,
            color=TEAL,
            marker="o",
            markersize=8,
            markerfacecolor=NAVY,
            linewidth=2.5,
        )
        axis.set_xticks(
            positions,
            [pd.Period(label, "M").strftime("%b %Y") for label in labels],
        )

        for position, value in zip(positions, values):
            axis.annotate(
                number(value),
                (position, value),
                textcoords="offset points",
                xytext=(0, 9),
                ha="center",
                color=NAVY,
            )

        if min(values) >= 0:
            axis.set_ylim(bottom=0, top=max(values) * 1.15 or 1)

        axis.yaxis.set_major_formatter(thousands)
        axis.set_xlabel(mpl_text(chart["label_axis"], 70))
        axis.set_ylabel(mpl_text(chart["value_axis"], 40))
        axis.grid(axis="y", alpha=0.25, color=NAVY)

    else:
        edges = chart["bin_edges"]
        widths = [b - a for a, b in zip(edges, edges[1:])]
        axis.bar(
            edges[:-1],
            values,
            width=widths,
            align="edge",
            color=BLUE,
            edgecolor="white",
            linewidth=1.5,
        )
        axis.set_xticks(edges, [number(edge) for edge in edges])

        if len(edges) > 8:
            axis.tick_params(axis="x", labelrotation=45)

        axis.yaxis.set_major_locator(MaxNLocator(integer=True))
        axis.set_xlabel(mpl_text(chart["label_axis"], 70))
        axis.set_ylabel(mpl_text(chart["value_axis"], 40))
        axis.grid(axis="y", alpha=0.25, color=NAVY)

    axis.set_title(
        mpl_text(chart["title"], 60),
        loc="left",
        color=NAVY,
        fontsize=14,
        fontweight="bold",
    )
    axis.spines["top"].set_visible(False)
    axis.spines["right"].set_visible(False)
    axis.set_axisbelow(True)
    figure.supxlabel(
        mpl_text(chart["footnote"], 110),
        x=0.01,
        ha="left",
        fontsize=8,
        color=MUTED,
    )

    buffer = BytesIO()
    figure.savefig(buffer, format="png", dpi=130, facecolor=BACKGROUND)
    figure.clear()

    return buffer.getvalue()


def render_html(chart: dict) -> bytes:
    kind = chart["chart_type"]
    labels = chart["labels"]
    values = chart["values"]
    height = 500

    if kind == "bar":
        height = int(bar_height(chart) * 100)
        trace = go.Bar(
            x=values,
            y=[web_text(label, 30) for label in labels],
            orientation="h",
            marker_color=TEAL,
            hovertemplate="%{y}: %{x:,}<extra></extra>",
        )
        x_title, y_title = chart["value_axis"], chart["label_axis"]
        x_axis = {"tickformat": ",", "rangemode": "tozero"}
        y_axis = {"autorange": "reversed"}

    elif kind == "line":
        trace = go.Scatter(
            x=[f"{label}-01" for label in labels],
            y=values,
            mode="lines+markers+text",
            text=[number(value) for value in values],
            textposition="top center",
            line={"color": TEAL, "width": 3},
            marker={"color": NAVY, "size": 10},
            hovertemplate="%{x|%b %Y}: %{y:,}<extra></extra>",
        )
        x_title, y_title = chart["label_axis"], chart["value_axis"]
        x_axis = {"type": "date", "tickformat": "%b %Y", "dtick": "M1"}
        y_axis = {"tickformat": ","}

        if min(values) >= 0:
            y_axis["range"] = [0, max(values) * 1.15 or 1]

    else:
        edges = chart["bin_edges"]
        trace = go.Bar(
            x=[(a + b) / 2 for a, b in zip(edges, edges[1:])],
            y=values,
            width=[b - a for a, b in zip(edges, edges[1:])],
            customdata=chart["interval_labels"],
            marker={"color": BLUE, "line": {"color": "white", "width": 1.5}},
            hovertemplate="%{customdata}: %{y} records<extra></extra>",
        )
        x_title, y_title = chart["label_axis"], chart["value_axis"]
        x_axis = {
            "tickvals": edges,
            "ticktext": [number(edge) for edge in edges],
        }
        y_axis = {"tickformat": "d", "rangemode": "tozero"}

    figure = go.Figure(trace)
    figure.update_layout(
        title={
            "text": web_text(chart["title"], 60),
            "font": {"color": NAVY, "size": 20},
            "x": 0.01,
        },
        font={"family": FONT, "color": NAVY},
        paper_bgcolor=BACKGROUND,
        plot_bgcolor="white",
        height=height,
        margin={"l": 80, "r": 40, "t": 80, "b": 120},
        xaxis={
            "title": web_text(x_title, 70),
            "gridcolor": "#E3E8EF",
            **x_axis,
        },
        yaxis={
            "title": web_text(y_title, 40),
            "gridcolor": "#E3E8EF",
            "automargin": True,
            **y_axis,
        },
        annotations=[
            {
                "text": web_text(chart["footnote"], 120),
                "xref": "paper",
                "yref": "paper",
                "x": 0,
                "y": -0.22,
                "xanchor": "left",
                "yanchor": "top",
                "showarrow": False,
                "align": "left",
                "font": {"size": 11, "color": MUTED},
            }
        ],
    )

    # include_plotlyjs=True embeds plotly.js, so the file opens offline.
    page = figure.to_html(
        full_html=True,
        include_plotlyjs=True,
        config={"displaylogo": False, "responsive": True},
    )

    return page.encode("utf-8")
