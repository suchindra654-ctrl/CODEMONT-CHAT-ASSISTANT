import json
import textwrap
from datetime import datetime, timezone


PAGE_WIDTH = 595
PAGE_HEIGHT = 842
LEFT_MARGIN = 48
TOP_MARGIN = 790
BOTTOM_MARGIN = 48
LINE_HEIGHT = 14
MAX_LINE_CHARS = 96
MAX_CHART_POINTS_IN_EXPORT = 100


def _wrap(value, width=MAX_LINE_CHARS):
    text = str(value or "").replace("\r\n", "\n").replace("\r", "\n")
    lines = []
    for paragraph in text.split("\n"):
        wrapped = textwrap.wrap(
            paragraph.expandtabs(4),
            width=width,
            break_long_words=True,
            break_on_hyphens=False,
        )
        lines.extend(wrapped or [""])
    return lines


def _pdf_string(value):
    # The built-in PDF font uses WinAnsi. Replace unsupported glyphs safely.
    encoded = str(value).encode("cp1252", errors="replace")
    return b"<" + encoded.hex().upper().encode("ascii") + b">"


def _message_metadata(message):
    raw = getattr(message, "metadata_json", None)
    if not raw:
        return {}
    try:
        value = json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        return {}
    return value if isinstance(value, dict) else {}


def _message_lines(message):
    created_at = getattr(message, "created_at", None)
    timestamp = created_at.isoformat() if created_at else "Time unavailable"
    role = str(getattr(message, "role", "message")).upper()
    lines = [f"{role}  |  {timestamp}"]
    lines.extend(_wrap(getattr(message, "content", "")))

    metadata = _message_metadata(message)
    citations = metadata.get("citations")
    if isinstance(citations, list) and citations:
        lines.append("Sources:")
        for citation in citations:
            if not isinstance(citation, dict):
                continue
            source = citation.get("filename") or citation.get("document_id") or "Source"
            page = citation.get("page_number")
            lines.extend(_wrap(f"- {source}" + (f" (page {page})" if page else "")))

    chart = metadata.get("chart")
    if isinstance(chart, dict):
        lines.extend(_chart_lines(chart))

    lines.append("")
    return lines


def _chart_lines(chart):
    chart_type = chart.get("type", "chart")
    title = chart.get("title") or "Untitled chart"
    lines = [f"Chart: {title} ({chart_type})"]
    points = chart.get("data", [])
    if not isinstance(points, list):
        return lines

    for point in points[:MAX_CHART_POINTS_IN_EXPORT]:
        if not isinstance(point, dict):
            continue
        if "label" in point:
            value = f"{point.get('label')}: {point.get('value')}"
        else:
            value = f"x={point.get('x')}, y={point.get('y')}"
        lines.extend(_wrap(f"  {value}"))

    omitted = len(points) - MAX_CHART_POINTS_IN_EXPORT
    if omitted > 0:
        lines.append(f"  ... {omitted} additional chart points omitted")
    return lines


def _build_page_stream(lines, page_number, page_count):
    commands = []
    y = TOP_MARGIN
    for index, line in enumerate(lines):
        font_size = 15 if page_number == 1 and index == 0 else 9
        commands.extend([
            f"BT /F1 {font_size} Tf 1 0 0 1 {LEFT_MARGIN} {y} Tm ".encode("ascii"),
            _pdf_string(line),
            b" Tj ET\n",
        ])
        y -= LINE_HEIGHT if font_size == 9 else 22

    footer = f"CODEMONK  |  Page {page_number} of {page_count}"
    commands.extend([
        b"BT /F1 8 Tf 1 0 0 1 48 28 Tm ",
        _pdf_string(footer),
        b" Tj ET\n",
    ])
    return b"".join(commands)


def create_conversation_pdf(conversation, messages):
    """Create a dependency-free, paginated PDF of a saved conversation."""

    title = getattr(conversation, "title", "Conversation") or "Conversation"
    conversation_id = getattr(conversation, "id", "")
    created_at = getattr(conversation, "created_at", None)
    export_time = datetime.now(timezone.utc).isoformat(timespec="seconds")

    lines = [
        f"Conversation: {title}",
        f"Conversation ID: {conversation_id}",
        f"Created: {created_at.isoformat() if created_at else 'Unavailable'}",
        f"Exported: {export_time}",
        "",
    ]
    for message in messages:
        lines.extend(_message_lines(message))

    max_lines_per_page = max(
        1,
        (TOP_MARGIN - BOTTOM_MARGIN) // LINE_HEIGHT,
    )
    pages = [
        lines[index:index + max_lines_per_page]
        for index in range(0, len(lines), max_lines_per_page)
    ] or [[]]

    objects = [None] * (4 + 2 * len(pages))
    objects[1] = b"<< /Type /Catalog /Pages 2 0 R >>"
    page_ids = [4 + 2 * index for index in range(len(pages))]
    kids = b" ".join(f"{page_id} 0 R".encode("ascii") for page_id in page_ids)
    objects[2] = b"<< /Type /Pages /Kids [" + kids + f"] /Count {len(pages)} >>".encode("ascii")
    objects[3] = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"

    for index, page_lines in enumerate(pages):
        page_id = page_ids[index]
        content_id = page_id + 1
        stream = _build_page_stream(page_lines, index + 1, len(pages))
        objects[page_id] = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {PAGE_WIDTH} {PAGE_HEIGHT}] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_id} 0 R >>"
        ).encode("ascii")
        objects[content_id] = (
            f"<< /Length {len(stream)} >>\nstream\n".encode("ascii")
            + stream
            + b"endstream"
        )

    output = bytearray(b"%PDF-1.4\n%CODEMONK\n")
    offsets = [0]
    for object_id in range(1, len(objects)):
        offsets.append(len(output))
        output.extend(f"{object_id} 0 obj\n".encode("ascii"))
        output.extend(objects[object_id])
        output.extend(b"\nendobj\n")

    xref_offset = len(output)
    output.extend(f"xref\n0 {len(objects)}\n".encode("ascii"))
    output.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        output.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    output.extend(
        f"trailer\n<< /Size {len(objects)} /Root 1 0 R >>\n"
        f"startxref\n{xref_offset}\n%%EOF\n".encode("ascii")
    )
    return bytes(output)
