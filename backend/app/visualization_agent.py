"""Visualization Agent (Week 6, Sunday).

It asks the Analytics Agent for verified numbers, puts them into one
chart_data object, and draws that object twice: interactive HTML (Plotly)
and PNG (Matplotlib). It never calculates totals itself, and it never
accepts chart values from the client.
"""
from uuid import uuid4

import pandas as pd

from app.analytics import default_bin_edges, histogram_counts
from app.analytics_agent import prepare_data, run_analytics_agent
from app.charts import number, render_html, render_png
from app.handoff import agent_response
from app.schemas import AnalyticsAgentRequest, VisualizationAgentRequest
from app.storage import save_chart


MEDIA_TYPES = {"html": "text/html", "png": "image/png"}

BIN_RULE = (
    "Each interval includes its lower edge and excludes its upper edge, "
    "except the last interval, which includes both."
)


def unit_label(name: str, currency: str | None) -> str:
    return f"{name} ({currency})" if currency else name


def missing_months(periods: list) -> list:
    present = {pd.Period(period, "M") for period in periods}
    every = pd.period_range(min(present), max(present), freq="M")
    return [str(period) for period in every if period not in present]


def interval_labels(edges: list) -> list:
    labels = [
        f"{number(low)} to under {number(high)}"
        for low, high in zip(edges[:-2], edges[1:-1])
    ]
    labels.append(f"{number(edges[-2])} to {number(edges[-1])} (inclusive)")
    return labels


def run_visualization_agent(
    request: VisualizationAgentRequest,
    record: dict,
    df: pd.DataFrame,
    formats: tuple = ("html", "png"),
) -> dict:
    """formats: which files to draw. The endpoint always draws both; the
    Report Agent asks for the PNG only, because a PDF cannot hold HTML."""

    def respond(result, warnings, questions, definitions=None):
        response = agent_response(
            agent="visualization_agent",
            task_id=request.task_id,
            record=record,
            result=result,
            warnings=warnings,
            questions=questions,
        )
        response["definitions"] = definitions
        return response

    # 1. Get verified numbers from the Analytics Agent, in-process.
    analytics_request = AnalyticsAgentRequest(
        task_id=request.task_id,
        dataset_id=request.dataset_id,
        operation="overview",
        value_column=request.value_column,
        category_column=request.category_column,
        date_column=request.date_column,
        time_grain=request.time_grain,
        currency=request.currency,
        remove_duplicates=request.remove_duplicates,
    )
    analysis = run_analytics_agent(analytics_request, record, df)

    if analysis["status"] != "completed":
        return respond(None, analysis["warnings"], analysis["questions"])

    result = analysis["result"]
    warnings = list(analysis["warnings"])
    definitions = dict(analysis["definitions"])
    value_axis = unit_label(f"Total {request.value_column}", request.currency)
    footnote = (
        f"Source: {record['filename']}, "
        f"{definitions['rows_included']} records."
    )

    # 2. Put the verified numbers into one chart_data object.
    if request.chart_type == "bar":
        items = result["category_totals"]
        chart = {
            "title": (
                f"Total {request.value_column} by {request.category_column}"
            ),
            "label_axis": request.category_column,
            "value_axis": value_axis,
            "labels": [item["category"] for item in items],
            "values": [item["total"] for item in items],
            "source": "analytics_agent.category_totals",
        }

    elif request.chart_type == "line":
        items = result["period_totals"]
        gaps = missing_months([item["period"] for item in items])

        if gaps:
            warnings.append(
                f"No records in {', '.join(gaps)}. These months are not "
                "filled with 0; the line joins the nearest months that "
                "have records."
            )

        chart = {
            "title": f"Total {request.value_column} by month",
            "label_axis": "Month",
            "value_axis": value_axis,
            "labels": [item["period"] for item in items],
            "values": [item["total"] for item in items],
            "source": "analytics_agent.period_totals",
        }
        footnote += " Supplied records only; a month may be incomplete."

    else:
        # A histogram needs the individual values, not totals. They come
        # from the same validated copy the Analytics Agent uses.
        prepared, _, _, _ = prepare_data(analytics_request, record, df)
        values = prepared[request.value_column]
        edges = request.bin_edges or default_bin_edges(values)
        outside = int(((values < edges[0]) | (values > edges[-1])).sum())

        if outside:
            return respond(
                None,
                warnings,
                [
                    f"Values outside the bin edges {number(edges[0])} to "
                    f"{number(edges[-1])}: {outside}. Widen the edges; "
                    "a histogram never drops values silently."
                ],
            )

        counts = histogram_counts(values, edges)
        labels = interval_labels(edges)
        definitions["bin_edges"] = edges
        definitions["bin_source"] = (
            "requested" if request.bin_edges else "automatic (Sturges rule)"
        )
        definitions["bin_rule"] = BIN_RULE
        chart = {
            "title": f"Distribution of {request.value_column}",
            "label_axis": unit_label(request.value_column, request.currency),
            "value_axis": "Number of records",
            "labels": labels,
            "interval_labels": labels,
            "values": counts,
            "bin_edges": edges,
            "source": "individual values after the Analytics Agent's checks",
        }
        footnote += " " + BIN_RULE

    chart = {
        "chart_type": request.chart_type,
        **chart,
        "unit": request.currency,
        "footnote": footnote,
    }

    # 3. Draw the same chart_data in each format, then save all or none.
    chart_id = str(uuid4())
    renderers = {"html": render_html, "png": render_png}
    files = {file_format: renderers[file_format](chart) for file_format in formats}
    save_chart(chart_id, files)

    artifacts = [
        {
            "format": file_format,
            "media_type": MEDIA_TYPES[file_format],
            "filename": f"zanyra-chart-{chart_id}.{file_format}",
            "size_bytes": len(content),
            "download_url": f"/charts/{chart_id}/{file_format}",
        }
        for file_format, content in files.items()
    ]

    return respond(
        {
            "chart_id": chart_id,
            "chart_type": request.chart_type,
            # No model chooses the chart yet; the request names it.
            "selection_mode": "explicit",
            "title": chart["title"],
            "chart_data": chart,
            "artifacts": artifacts,
        },
        warnings,
        [],
        definitions,
    )
