import json
import math
import unicodedata
from datetime import datetime, timezone
from html import escape
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    Flowable,
    HRFlowable,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


INK = colors.HexColor("#23352D")
FOREST = colors.HexColor("#285B47")
SAGE = colors.HexColor("#EAF1EA")
PALE = colors.HexColor("#F6F8F5")
GOLD = colors.HexColor("#C89554")
MUTED = colors.HexColor("#78857C")
LINE = colors.HexColor("#DDE5DD")
WHITE = colors.white
PAGE_MARGIN = 18 * mm
MAX_CHART_PLOT_POINTS = 12
MAX_CHART_TABLE_POINTS = 24
MAX_SQL_CHARS = 5000


_DASHES = str.maketrans({"\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-", "\u2014": "-", "\u2212": "-"})
_REPLACEMENTS = {"\u20b9": "INR ", "\u2026": "...", "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"'}


def _plain_text(value):
    text = str(value if value is not None else "").translate(_DASHES)
    for original, replacement in _REPLACEMENTS.items():
        text = text.replace(original, replacement)
    text = "".join(char for char in text if char in "\n\t" or unicodedata.category(char)[0] != "C")
    return text.encode("cp1252", errors="replace").decode("cp1252")


def _paragraph_text(value):
    return escape(_plain_text(value)).replace("\n", "<br/>\n")


def _timestamp(value):
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC") if value.tzinfo else value.strftime("%Y-%m-%d %H:%M")
    return _plain_text(value) if value else "Time unavailable"


def _message_metadata(message):
    raw = getattr(message, "metadata_json", None)
    if not raw:
        return {}
    try:
        value = json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        return {}
    return value if isinstance(value, dict) else {}


def _chart_points(chart):
    chart_type = str(chart.get("type", "")).lower()
    points = chart.get("data", [])
    if chart_type not in {"bar", "line", "pie", "scatter"} or not isinstance(points, list):
        return []

    clean = []
    for point in points:
        if not isinstance(point, dict):
            continue
        try:
            y_value = float(point.get("value") if chart_type != "scatter" else point.get("y"))
            if not math.isfinite(y_value):
                continue
            if chart_type == "scatter":
                x_value = float(point.get("x"))
                if not math.isfinite(x_value):
                    continue
                clean.append({"x": x_value, "y": y_value})
            else:
                clean.append({"label": _plain_text(point.get("label", "")), "value": y_value})
        except (TypeError, ValueError):
            continue
    return clean


class ChartPlot(Flowable):
    """Draw a compact, vector chart so it stays sharp when printed."""

    def __init__(self, chart, points):
        super().__init__()
        self.chart_type = chart.get("type", "bar")
        self.points = points[:MAX_CHART_PLOT_POINTS]
        self.total_points = len(points)
        self.width = 160 * mm
        self.height = 57 * mm
        self.x_label = _plain_text(chart.get("x_label") or chart.get("x_column") or "Category")
        self.y_label = _plain_text(chart.get("y_label") or chart.get("y_column") or "Value")

    def wrap(self, available_width, available_height):
        self.width = min(available_width, 160 * mm)
        return self.width, self.height

    def _axes(self, canvas, left, bottom, plot_width, plot_height, min_value, max_value):
        canvas.setStrokeColor(LINE)
        canvas.setLineWidth(0.6)
        canvas.line(left, bottom, left, bottom + plot_height)
        canvas.line(left, bottom, left + plot_width, bottom)
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(MUTED)
        canvas.drawRightString(left - 5, bottom - 2, f"{min_value:,.2f}"[:12])
        canvas.drawRightString(left - 5, bottom + plot_height - 2, f"{max_value:,.2f}"[:12])
        canvas.setStrokeColor(colors.HexColor("#EEF1EE"))
        canvas.line(left, bottom + plot_height, left + plot_width, bottom + plot_height)

    def draw(self):
        canvas = self.canv
        canvas.saveState()
        canvas.setFillColor(PALE)
        canvas.setStrokeColor(LINE)
        canvas.roundRect(0, 0, self.width, self.height, 7, fill=1, stroke=1)
        left, bottom = 39, 27
        plot_width = max(80, self.width - 54)
        plot_height = self.height - 42
        points = self.points

        if self.chart_type == "pie":
            usable = [point for point in points if point["value"] > 0]
            total = sum(point["value"] for point in usable)
            if total > 0:
                center_x = min(self.width * 0.37, 100)
                center_y = self.height / 2
                radius = min(42, self.height * 0.34)
                start = 90
                palette = [FOREST, GOLD, colors.HexColor("#718FB1"), colors.HexColor("#C47864"), colors.HexColor("#8D78B7"), colors.HexColor("#5C9A85")]
                for index, point in enumerate(usable):
                    extent = 360 * point["value"] / total
                    canvas.setFillColor(palette[index % len(palette)])
                    canvas.wedge(center_x - radius, center_y - radius, center_x + radius, center_y + radius, start, extent, fill=1, stroke=0)
                    start += extent
                legend_x = min(self.width * 0.61, 165)
                canvas.setFont("Helvetica", 7.5)
                for index, point in enumerate(usable[:8]):
                    y = self.height - 23 - index * 13
                    canvas.setFillColor(palette[index % len(palette)])
                    canvas.rect(legend_x, y - 2, 6, 6, fill=1, stroke=0)
                    canvas.setFillColor(INK)
                    label = point["label"]
                    canvas.drawString(legend_x + 11, y - 2, f"{label[:20]}  {point['value']:,.2f}")
        elif points:
            if self.chart_type == "scatter":
                xs = [point["x"] for point in points]
                ys = [point["y"] for point in points]
                x_min, x_max = min(xs), max(xs)
                y_min, y_max = min(ys), max(ys)
                if x_min == x_max:
                    x_min, x_max = x_min - 0.5, x_max + 0.5
                if y_min == y_max:
                    y_min, y_max = min(0, y_min - 0.5), y_max + 0.5
                self._axes(canvas, left, bottom, plot_width, plot_height, y_min, y_max)
                canvas.setFillColor(FOREST)
                for point in points:
                    px = left + ((point["x"] - x_min) / (x_max - x_min)) * plot_width
                    py = bottom + ((point["y"] - y_min) / (y_max - y_min)) * plot_height
                    canvas.circle(px, py, 2.4, fill=1, stroke=0)
                canvas.setFillColor(MUTED)
                canvas.setFont("Helvetica", 7)
                canvas.drawCentredString(left + plot_width / 2, 7, f"{self.x_label[:36]}  vs  {self.y_label[:36]}")
            else:
                values = [point["value"] for point in points]
                low = min(0.0, min(values))
                high = max(values) if max(values) != low else low + 1
                self._axes(canvas, left, bottom, plot_width, plot_height, low, high)
                zero_y = bottom + ((0 - low) / (high - low)) * plot_height
                count = len(points)
                slot = plot_width / count
                canvas.setFont("Helvetica", 6.5)
                canvas.setFillColor(MUTED)
                for index, point in enumerate(points):
                    center_x = left + slot * (index + 0.5)
                    value_y = bottom + ((point["value"] - low) / (high - low)) * plot_height
                    if self.chart_type == "line":
                        if index:
                            prev = points[index - 1]
                            prev_x = left + slot * (index - 0.5)
                            prev_y = bottom + ((prev["value"] - low) / (high - low)) * plot_height
                            canvas.setStrokeColor(FOREST)
                            canvas.setLineWidth(1.7)
                            canvas.line(prev_x, prev_y, center_x, value_y)
                        canvas.setFillColor(FOREST)
                        canvas.circle(center_x, value_y, 2.5, fill=1, stroke=0)
                    else:
                        bar_width = min(20, slot * 0.56)
                        canvas.setFillColor(FOREST)
                        canvas.roundRect(center_x - bar_width / 2, min(zero_y, value_y), bar_width, max(1, abs(value_y - zero_y)), 2, fill=1, stroke=0)
                    label = point["label"]
                    label = label if len(label) <= 12 else label[:11] + "..."
                    canvas.drawCentredString(center_x, 11, label)
                canvas.setFillColor(MUTED)
                canvas.setFont("Helvetica", 7)
                canvas.drawRightString(self.width - 12, self.height - 12, self.y_label[:30])
        else:
            canvas.setFillColor(MUTED)
            canvas.setFont("Helvetica", 9)
            canvas.drawCentredString(self.width / 2, self.height / 2, "No numeric chart values available")

        canvas.restoreState()


def _styles():
    base = getSampleStyleSheet()
    return {
        "kicker": ParagraphStyle("ExportKicker", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=8, leading=11, textColor=FOREST, spaceAfter=5, tracking=1.3),
        "title": ParagraphStyle("ExportTitle", parent=base["Title"], fontName="Helvetica-Bold", fontSize=24, leading=29, textColor=INK, alignment=TA_LEFT, spaceAfter=6),
        "subtitle": ParagraphStyle("ExportSubtitle", parent=base["Normal"], fontName="Helvetica", fontSize=9, leading=13, textColor=MUTED, spaceAfter=11),
        "section": ParagraphStyle("ExportSection", parent=base["Heading2"], fontName="Helvetica-Bold", fontSize=11, leading=14, textColor=INK, spaceBefore=9, spaceAfter=5, keepWithNext=True),
        "role": ParagraphStyle("ExportRole", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=8, leading=11, textColor=FOREST, spaceBefore=6, spaceAfter=4),
        "body": ParagraphStyle("ExportBody", parent=base["BodyText"], fontName="Helvetica", fontSize=9, leading=13.5, textColor=INK, backColor=PALE, borderColor=LINE, borderWidth=0.5, borderPadding=8, spaceAfter=10, splitLongWords=1, allowWidows=0, allowOrphans=0),
        "user_body": ParagraphStyle("ExportUserBody", parent=base["BodyText"], fontName="Helvetica", fontSize=9, leading=13.5, textColor=INK, backColor=SAGE, borderColor=colors.HexColor("#D6E4D7"), borderWidth=0.5, borderPadding=8, spaceAfter=10, splitLongWords=1, allowWidows=0, allowOrphans=0),
        "small": ParagraphStyle("ExportSmall", parent=base["Normal"], fontName="Helvetica", fontSize=7.5, leading=10, textColor=MUTED, spaceAfter=3),
        "source_label": ParagraphStyle("ExportSourceLabel", parent=base["Normal"], fontName="Helvetica", fontSize=7.5, leading=10, textColor=MUTED, spaceBefore=4, spaceAfter=2),
        "citation": ParagraphStyle("ExportCitation", parent=base["Normal"], fontName="Helvetica", fontSize=8, leading=11, textColor=INK, leftIndent=8, spaceAfter=2),
        "code": ParagraphStyle("ExportCode", parent=base["Code"], fontName="Courier", fontSize=7, leading=9, textColor=colors.HexColor("#40584A"), backColor=PALE, borderColor=LINE, borderWidth=0.5, borderPadding=7, splitLongWords=1, spaceAfter=8),
        "chart_title": ParagraphStyle("ExportChartTitle", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=9, leading=12, textColor=INK, spaceBefore=3, spaceAfter=5, keepWithNext=True),
    }


def _header_footer(canvas, document):
    canvas.saveState()
    page_width, page_height = A4
    canvas.setStrokeColor(LINE)
    canvas.setLineWidth(0.6)
    canvas.line(PAGE_MARGIN, page_height - 12 * mm, page_width - PAGE_MARGIN, page_height - 12 * mm)
    canvas.setFillColor(FOREST)
    canvas.setFont("Helvetica-Bold", 8)
    canvas.drawString(PAGE_MARGIN, page_height - 9 * mm, "CODEMONK")
    canvas.setFillColor(MUTED)
    canvas.setFont("Helvetica", 7)
    canvas.drawRightString(page_width - PAGE_MARGIN, page_height - 9 * mm, "CONVERSATION EXPORT")
    canvas.line(PAGE_MARGIN, 12 * mm, page_width - PAGE_MARGIN, 12 * mm)
    canvas.setFillColor(MUTED)
    canvas.setFont("Helvetica", 7)
    canvas.drawString(PAGE_MARGIN, 8 * mm, "Generated from saved conversation history")
    canvas.drawRightString(page_width - PAGE_MARGIN, 8 * mm, f"Page {document.page}")
    canvas.restoreState()


def _message_flowables(message, styles):
    role = _plain_text(getattr(message, "role", "message")).upper()
    timestamp = _timestamp(getattr(message, "created_at", None))
    role_color = FOREST if role == "ASSISTANT" else GOLD
    header = Table(
        [[Paragraph(f'<font color="{role_color.hexval()}">{escape(role)}</font>', styles["role"]), Paragraph(escape(timestamp), ParagraphStyle("MessageTime", parent=styles["small"], alignment=TA_RIGHT))]],
        colWidths=[None, 42 * mm],
        hAlign="LEFT",
    )
    header.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "BOTTOM"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
    ]))
    body = Paragraph(_paragraph_text(getattr(message, "content", "")), styles["user_body"] if role == "USER" else styles["body"])
    flowables = [header, body]

    metadata = _message_metadata(message)
    citations = metadata.get("citations", [])
    if isinstance(citations, list) and citations:
        flowables.append(Paragraph("Sources", styles["source_label"]))
        for citation in citations:
            if not isinstance(citation, dict):
                continue
            source = citation.get("filename") or (f"Document {citation.get('document_id')}" if citation.get("document_id") else "Source")
            details = []
            if citation.get("page_number"):
                details.append(f"page {citation['page_number']}")
            if citation.get("document_version"):
                details.append(f"version {_plain_text(citation['document_version'])}")
            suffix = f" ({', '.join(details)})" if details else ""
            flowables.append(Paragraph(f"- {escape(_plain_text(source + suffix))}", styles["citation"]))

    chart = metadata.get("chart")
    if isinstance(chart, dict):
        points = _chart_points(chart)
        if points:
            flowables.append(KeepTogether([
                Paragraph(escape(_plain_text(chart.get("title") or "Data visualization")), styles["chart_title"]),
                ChartPlot(chart, points),
            ]))
            shown = points[:MAX_CHART_TABLE_POINTS]
            if chart.get("type") == "scatter":
                rows = [[_plain_text(chart.get("x_label") or "X"), _plain_text(chart.get("y_label") or "Y")]]
                rows.extend([[f"{point['x']:,.3f}", f"{point['y']:,.3f}"] for point in shown])
            else:
                rows = [[_plain_text(chart.get("x_label") or "Category"), _plain_text(chart.get("y_label") or "Value")]]
                rows.extend([[point["label"], f"{point['value']:,.2f}"] for point in shown])
            table = Table(rows, colWidths=[None, 35 * mm], repeatRows=1, hAlign="LEFT")
            table.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), FOREST),
                ("TEXTCOLOR", (0, 0), (-1, 0), WHITE),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
                ("FONTSIZE", (0, 0), (-1, -1), 7.5),
                ("LEADING", (0, 0), (-1, -1), 10),
                ("TEXTCOLOR", (0, 1), (-1, -1), INK),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WHITE, PALE]),
                ("GRID", (0, 0), (-1, -1), 0.35, LINE),
                ("ALIGN", (1, 1), (1, -1), "RIGHT"),
                ("LEFTPADDING", (0, 0), (-1, -1), 7),
                ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]))
            flowables.extend([table, Spacer(1, 5)])
            if len(points) > len(shown):
                flowables.append(Paragraph(f"Showing {len(shown)} of {len(points)} chart data points.", styles["small"]))

    database = metadata.get("database", {})
    sql = metadata.get("sql") or (database.get("sql") if isinstance(database, dict) else None)
    tables = metadata.get("source_tables") or (database.get("source_tables", []) if isinstance(database, dict) else [])
    if tables:
        flowables.append(Paragraph(f"Source tables: {escape(_plain_text(', '.join(map(str, tables))))}", styles["small"]))
    if isinstance(sql, str) and sql.strip():
        sql_text = _plain_text(sql[:MAX_SQL_CHARS])
        if len(sql) > MAX_SQL_CHARS:
            sql_text += "\n... SQL text truncated in PDF export."
        flowables.append(Paragraph("SQL evidence", styles["small"]))
        flowables.append(Paragraph(escape(sql_text).replace("\n", "<br/>"), styles["code"]))

    flowables.append(Spacer(1, 8))
    return flowables


def create_conversation_pdf(conversation, messages):
    """Create a styled, paginated PDF of a saved conversation."""

    buffer = BytesIO()
    title = _plain_text(getattr(conversation, "title", "Conversation") or "Conversation")
    conversation_id = getattr(conversation, "id", "")
    created_at = _timestamp(getattr(conversation, "created_at", None))
    exported_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    styles = _styles()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=PAGE_MARGIN,
        leftMargin=PAGE_MARGIN,
        topMargin=25 * mm,
        bottomMargin=19 * mm,
        title=f"Conversation - {title}",
        author="CODEMONK",
        subject="Saved assistant conversation",
    )

    story = [
        Spacer(1, 8 * mm),
        Paragraph("CODEMONK  /  CHAT ARCHIVE", styles["kicker"]),
        Paragraph(escape(title), styles["title"]),
        Paragraph("Conversation transcript and saved evidence", styles["subtitle"]),
        HRFlowable(width="100%", thickness=1.1, color=GOLD, spaceBefore=2, spaceAfter=10),
    ]

    metadata = Table(
        [[
            Paragraph(f'<font color="{MUTED.hexval()}">CONVERSATION</font><br/><b>#{escape(_plain_text(conversation_id))}</b>', styles["small"]),
            Paragraph(f'<font color="{MUTED.hexval()}">STARTED</font><br/><b>{escape(created_at)}</b>', styles["small"]),
            Paragraph(f'<font color="{MUTED.hexval()}">MESSAGES</font><br/><b>{len(messages)}</b>', styles["small"]),
        ]],
        colWidths=[None, None, 30 * mm],
        hAlign="LEFT",
    )
    metadata.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), PALE),
        ("BOX", (0, 0), (-1, -1), 0.6, LINE),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 9),
        ("RIGHTPADDING", (0, 0), (-1, -1), 9),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.extend([metadata, Spacer(1, 7), Paragraph(f"Exported {escape(exported_at)}", styles["small"]), Spacer(1, 10)])

    for index, message in enumerate(messages):
        story.extend(_message_flowables(message, styles))

    doc.build(story, onFirstPage=_header_footer, onLaterPages=_header_footer)
    return buffer.getvalue()
