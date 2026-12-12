"""The Report Agent's PDF (Week 8, Sunday).

build_story() turns one finished report dict into ReportLab flowables, one
section per field; render_pdf() builds the A4 file in memory. Nothing here
calculates or words anything: every number and sentence arrives ready.

All dataset and model text is escaped before it reaches a Paragraph, so
"R&D < 10%" prints as text. Only this file's own tags (<b>, <i>, <font>)
are markup.
"""
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

import matplotlib
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Image,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


NAVY = colors.HexColor("#0A2540")
TEAL = colors.HexColor("#008C99")
LIGHT = colors.HexColor("#EEF5FB")
MUTED = colors.HexColor("#5B6B7F")
PRIORITY_COLORS = {"High": "#C0392B", "Medium": "#B9770E", "Low": "#1F7A4D"}

CHART_WIDTH = 16 * cm
CHART_MAX_HEIGHT = 19 * cm


def register_fonts() -> tuple[str, bool]:
    """Use DejaVu Sans (shipped with Matplotlib) so text such as the naira
    sign prints. Built-in Helvetica cannot draw it and shows a box."""
    folder = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
    files = {
        "DejaVuSans": "DejaVuSans.ttf",
        "DejaVuSans-Bold": "DejaVuSans-Bold.ttf",
        "DejaVuSans-Oblique": "DejaVuSans-Oblique.ttf",
        "DejaVuSans-BoldOblique": "DejaVuSans-BoldOblique.ttf",
    }

    try:
        for name, filename in files.items():
            if name not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(TTFont(name, str(folder / filename)))

        pdfmetrics.registerFontFamily(
            "DejaVuSans",
            normal="DejaVuSans",
            bold="DejaVuSans-Bold",
            italic="DejaVuSans-Oblique",
            boldItalic="DejaVuSans-BoldOblique",
        )
        return "DejaVuSans", True
    except Exception:
        return "Helvetica", False


FONT, UNICODE = register_fonts()
BOLD = "DejaVuSans-Bold" if UNICODE else "Helvetica-Bold"

_base = getSampleStyleSheet()
TITLE = ParagraphStyle(
    "ReportTitle", parent=_base["Title"], fontName=BOLD, textColor=NAVY,
    fontSize=24, leading=30, alignment=TA_LEFT,
)
H2 = ParagraphStyle(
    "ReportH2", parent=_base["Heading2"], fontName=BOLD, textColor=TEAL,
    spaceBefore=14, spaceAfter=6,
)
BODY = ParagraphStyle(
    "ReportBody", parent=_base["BodyText"], fontName=FONT, fontSize=10.5,
    leading=15,
)
SMALL = ParagraphStyle(
    "ReportSmall", parent=BODY, fontSize=9, leading=12.5, textColor=MUTED,
)
CELL = ParagraphStyle("ReportCell", parent=BODY, fontSize=9.5, leading=12.5)
HEAD_CELL = ParagraphStyle(
    "ReportHeadCell", parent=CELL, fontName=BOLD, textColor=colors.white,
)


def text(value) -> str:
    """Dataset or model text, made safe for a Paragraph."""
    value = str(value)

    if not UNICODE:
        value = value.encode("latin-1", errors="replace").decode("latin-1")

    return escape(value).replace("\n", "<br/>")


def P(value, style=BODY) -> Paragraph:
    return Paragraph(text(value), style)


def chart_image(path: str) -> Image:
    """The chart at full text width, keeping its own shape."""
    width, height = ImageReader(path).getSize()
    draw_width = CHART_WIDTH
    draw_height = CHART_WIDTH * height / width

    if draw_height > CHART_MAX_HEIGHT:
        draw_width *= CHART_MAX_HEIGHT / draw_height
        draw_height = CHART_MAX_HEIGHT

    return Image(path, width=draw_width, height=draw_height)


def kpi_table(kpis: list) -> Table:
    rows = [[Paragraph("Metric", HEAD_CELL), Paragraph("Value", HEAD_CELL)]]
    rows += [[P(item["metric"], CELL), P(item["value"], CELL)] for item in kpis]
    table = Table(rows, colWidths=[7.5 * cm, 9.5 * cm], repeatRows=1, hAlign="LEFT")
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT]),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.lightgrey),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    return table


def build_story(report: dict) -> list:
    story = []

    # 1. Cover
    story += [
        Spacer(1, 4 * cm),
        P("ZANYRA Mini  |  ZubeVision Tech Academy", SMALL),
        Spacer(1, 0.3 * cm),
        P(report["title"], TITLE),
        Spacer(1, 0.6 * cm),
        P(f"Dataset: {report['dataset_name']}"),
        P(f"Generated: {report['generated_at']}"),
        P(f"Narrative: {report['narrative_label']}"),
        Spacer(1, 0.4 * cm),
        P(report["notice"], SMALL),
        PageBreak(),
    ]

    # 2. Executive summary
    story += [P("Executive Summary", H2), P(report["executive_summary"])]

    # 3. Key metrics (code)
    story += [P("Key Metrics", H2), kpi_table(report["kpis"])]

    # 4. Findings: the explanation, then the code-written evidence it cites
    story.append(P("Key Findings", H2))

    for number, finding in enumerate(report["findings"], 1):
        evidence = [
            Paragraph(
                f"<i>Evidence {text(fact['id'])}: {text(fact['text'])}</i>",
                SMALL,
            )
            for fact in finding["evidence"]
        ]
        story.append(KeepTogether([
            Paragraph(f"<b>{number}. {text(finding['title'])}</b>", BODY),
            P(finding["explanation"]),
            *evidence,
            Spacer(1, 0.3 * cm),
        ]))

    # 5. Charts (Visualization Agent PNGs)
    # The heading stays on the same page as the first chart.
    for number, chart in enumerate(report["charts"]):
        heading = [P("Charts", H2)] if number == 0 else []
        story += [
            KeepTogether(
                heading + [chart_image(chart["png_path"]), P(chart["caption"], SMALL)]
            ),
            Spacer(1, 0.5 * cm),
        ]

    # 6. Recommendations, colour-coded by priority
    story.append(P("Recommendations", H2))

    for item in report["recommendations"]:
        color = PRIORITY_COLORS[item["priority"]]
        story.append(KeepTogether([
            Paragraph(
                f'<font color="{color}"><b>[{item["priority"]}]</b></font> '
                f"<b>{text(item['action'])}</b>",
                BODY,
            ),
            P(item["reason"], SMALL),
            Spacer(1, 0.2 * cm),
        ]))

    # 7. Data quality notes, conclusion, and how the report was made
    if report["data_quality_notes"]:
        story.append(P("Data Quality Notes", H2))
        story += [P(f"- {note}") for note in report["data_quality_notes"]]

    story += [P("Conclusion", H2), P(report["conclusion"])]
    story += [P("How This Report Was Made", H2)]
    story += [P(f"- {line}", SMALL) for line in report["method"]]

    return story


def _footer(canvas, doc):
    canvas.saveState()
    canvas.setFont(FONT, 8)
    canvas.setFillColor(colors.grey)
    canvas.drawString(
        2 * cm, 1.2 * cm,
        "Generated by ZANYRA Mini | ZubeVision Tech Academy | Teaching prototype",
    )
    canvas.drawRightString(A4[0] - 2 * cm, 1.2 * cm, f"Page {doc.page}")
    canvas.restoreState()


def render_pdf(report: dict) -> bytes:
    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        title=report["title"],
        author="ZANYRA Mini",
        leftMargin=2 * cm,
        rightMargin=2 * cm,
        topMargin=2 * cm,
        bottomMargin=2 * cm,
    )
    document.build(build_story(report), onFirstPage=_footer, onLaterPages=_footer)
    return buffer.getvalue()
