import base64
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    Image,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


def safe_text(value):
    # Built-in PDF fonts have limited Unicode coverage.
    # This teaching version uses a plain-text fallback.
    text = str(value)
    text = text.encode("ascii", errors="replace").decode("ascii")
    return escape(text).replace("\n", "<br/>")


def display_number(value):
    if value is None:
        return "N/A"
    return f"{value:,.2f}"


def build_report(record: dict) -> bytes:
    result = record["result"]
    analytics = result["analytics"]
    profile = result["original_profile"]

    buffer = BytesIO()

    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=42,
        leftMargin=42,
        topMargin=42,
        bottomMargin=42,
    )

    styles = getSampleStyleSheet()
    styles["Title"].textColor = colors.HexColor("#0A2540")
    styles["Heading2"].textColor = colors.HexColor("#00A8A8")
    styles["BodyText"].fontSize = 10
    styles["BodyText"].leading = 15

    story = []

    def paragraph(text, style="BodyText"):
        story.append(
            Paragraph(safe_text(text), styles[style])
        )
        story.append(Spacer(1, 8))

    paragraph("ZANYRA Mini", "Title")
    paragraph("Clinic Operations Analytics Report", "Heading2")
    paragraph(f"File: {record['filename']}")
    paragraph(f"Uploaded: {record['created_at']}")
    paragraph("Teaching prototype - fictional demonstration data.")

    paragraph("Dataset profile", "Heading2")
    paragraph(
        f"Original rows: {profile['rows']} | "
        f"Columns: {profile['columns']} | "
        f"Duplicate rows: {profile['duplicate_rows']}"
    )

    missing_total = sum(profile["missing_values"].values())
    paragraph(f"Original missing cells: {missing_total}")

    paragraph("Cleaning actions", "Heading2")

    for action in result["cleaning_actions"]:
        paragraph(action)

    paragraph("Main results", "Heading2")
    paragraph(f"Rows analysed: {analytics['rows_analyzed']}")

    if analytics["total_revenue"] is not None:
        paragraph(
            "Total recorded revenue: "
            f"{display_number(analytics['total_revenue'])} "
            "(dataset currency)"
        )

    statistics = analytics["numeric_statistics"]

    if statistics:
        table_rows = [
            ["Column", "Count", "Mean", "Median"]
        ]

        for column, values in statistics.items():
            table_rows.append(
                [
                    Paragraph(
                        safe_text(column),
                        styles["BodyText"],
                    ),
                    str(values["count"]),
                    display_number(values["mean"]),
                    display_number(values["median"]),
                ]
            )

        table = Table(
            table_rows,
            colWidths=[185, 65, 110, 110],
            repeatRows=1,
            hAlign="LEFT",
        )

        table.setStyle(
            TableStyle(
                [
                    (
                        "BACKGROUND",
                        (0, 0),
                        (-1, 0),
                        colors.HexColor("#0A2540"),
                    ),
                    (
                        "TEXTCOLOR",
                        (0, 0),
                        (-1, 0),
                        colors.white,
                    ),
                    ("FONTSIZE", (0, 0), (-1, -1), 9),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
                    (
                        "GRID",
                        (0, 0),
                        (-1, -1),
                        0.4,
                        colors.lightgrey,
                    ),
                ]
            )
        )

        story.append(table)
        story.append(Spacer(1, 16))

    chart = result["chart_png_base64"]

    if chart:
        paragraph("Revenue chart", "Heading2")

        chart_bytes = BytesIO(base64.b64decode(chart))

        story.append(
            Image(
                chart_bytes,
                width=6.4 * inch,
                height=3.56 * inch,
            )
        )

        story.append(Spacer(1, 12))

    paragraph("Explanation", "Heading2")
    paragraph(result["insights"]["notice"])
    paragraph(result["insights"]["text"])

    paragraph("Assumptions and limits", "Heading2")

    for assumption in analytics["assumptions"]:
        paragraph(assumption)

    document.build(story)

    return buffer.getvalue()