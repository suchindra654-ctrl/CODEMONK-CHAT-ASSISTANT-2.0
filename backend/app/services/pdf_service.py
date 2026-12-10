from io import BytesIO
from xml.sax.saxutils import escape
from datetime import datetime

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    HRFlowable,
    Flowable,
    KeepTogether,
)
from reportlab.graphics.shapes import Drawing, Wedge
from reportlab.graphics import renderPDF


class ConversationChart(Flowable):
    """Draw a saved bar, line, or pie chart as vector graphics in the PDF."""

    def __init__(self, chart, width=165 * mm, height=85 * mm):
        super().__init__()
        self.chart = chart or {}
        self.width = width
        self.height = height

    def wrap(self, available_width, available_height):
        self.width = min(self.width, available_width)
        return self.width, self.height

    def draw(self):
        chart = self.chart
        chart_type = str(chart.get("chart_type", "")).lower()
        data = chart.get("data") or []
        x_key = chart.get("x_key", "label")
        y_key = chart.get("y_key", "value")
        unit = chart.get("unit", "")
        canvas = self.canv

        canvas.saveState()
        canvas.setStrokeColor(colors.HexColor("#D7E0EA"))
        canvas.setFillColor(colors.white)
        canvas.roundRect(0, 0, self.width, self.height, 6, stroke=1, fill=1)

        left = 38
        right = self.width - 16
        bottom = 27
        top = self.height - 17
        plot_w = max(10, right - left)
        plot_h = max(10, top - bottom)

        values = []
        labels = []
        for row in data:
            try:
                value = float(row.get(y_key, 0) or 0)
            except (TypeError, ValueError):
                value = 0.0
            values.append(value)
            labels.append(str(row.get(x_key, "")))

        if not values:
            canvas.setFillColor(colors.grey)
            canvas.setFont("Helvetica", 9)
            canvas.drawCentredString(
                self.width / 2, self.height / 2, "No chart data available"
            )
            canvas.restoreState()
            return

        max_value = max(values) if max(values) > 0 else 1
        min_value = min(0, min(values))
        span = max_value - min_value
        if span <= 0:
            span = 1

        # Plot baseline and horizontal grid lines.
        canvas.setStrokeColor(colors.HexColor("#E8EDF3"))
        canvas.setLineWidth(0.5)
        for tick in range(5):
            y = bottom + (plot_h * tick / 4)
            canvas.line(left, y, right, y)

        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor("#526174"))
        canvas.drawString(7, top - 3, "Value")

        if chart_type == "bar":
            slot = plot_w / max(1, len(values))
            bar_width = min(30, slot * 0.62)
            for i, value in enumerate(values):
                bar_h = max(1, (value / max_value) * (plot_h - 4))
                x = left + i * slot + (slot - bar_width) / 2
                canvas.setFillColor(colors.HexColor("#3478D4"))
                canvas.roundRect(x, bottom, bar_width, bar_h, 2, stroke=0, fill=1)
                canvas.setFillColor(colors.HexColor("#344256"))
                canvas.setFont("Helvetica", 6.5)
                label = labels[i][:18]
                canvas.saveState()
                canvas.translate(x + bar_width / 2, bottom - 5)
                canvas.rotate(35)
                canvas.drawRightString(0, 0, label)
                canvas.restoreState()
                canvas.setFont("Helvetica", 6)
                canvas.drawCentredString(
                    x + bar_width / 2,
                    min(top - 7, bottom + bar_h + 3),
                    f"{value:,.0f}"
                )

        elif chart_type == "line":
            points = []
            for i, value in enumerate(values):
                x = left + (plot_w / max(1, len(values) - 1)) * i
                y = bottom + ((value - min_value) / span) * (plot_h - 5)
                points.append((x, y))

            canvas.setStrokeColor(colors.HexColor("#0D9488"))
            canvas.setLineWidth(2)
            for first, second in zip(points, points[1:]):
                canvas.line(first[0], first[1], second[0], second[1])

            for i, (x, y) in enumerate(points):
                canvas.setFillColor(colors.HexColor("#0D9488"))
                canvas.circle(x, y, 3, stroke=0, fill=1)
                canvas.setFillColor(colors.HexColor("#344256"))
                canvas.setFont("Helvetica", 7)
                canvas.drawCentredString(x, bottom - 12, labels[i][:14])
                canvas.setFont("Helvetica", 6)
                canvas.drawCentredString(x, min(top - 6, y + 7), f"{values[i]:,.0f}")

        elif chart_type == "pie":
            total = sum(max(0, value) for value in values)
            if total <= 0:
                canvas.setFillColor(colors.grey)
                canvas.setFont("Helvetica", 9)
                canvas.drawCentredString(
                    self.width / 2, self.height / 2, "No positive values to display"
                )
            else:
                cx = self.width * 0.37
                cy = self.height * 0.51
                radius = min(29 * mm, self.height * 0.36)
                palette = [
                    colors.HexColor("#3478D4"),
                    colors.HexColor("#0D9488"),
                    colors.HexColor("#8B5CF6"),
                    colors.HexColor("#F59E0B"),
                    colors.HexColor("#E05D5D"),
                    colors.HexColor("#64748B"),
                    colors.HexColor("#65A30D"),
                    colors.HexColor("#DB2777"),
                ]
                angle = 0
                legend_x = self.width * 0.66
                legend_y = self.height - 24
                for i, (label, value) in enumerate(zip(labels, values)):
                    positive = max(0, value)
                    if positive <= 0:
                        continue
                    extent = 360 * positive / total
                    drawing = Drawing(self.width, self.height)
                    drawing.add(Wedge(
                        cx, cy, radius, angle, extent,
                        fillColor=palette[i % len(palette)],
                        strokeColor=colors.white,
                        strokeWidth=0.8
                    ))
                    renderPDF.draw(drawing, canvas, 0, 0)
                    angle += extent

                    color = palette[i % len(palette)]
                    canvas.setFillColor(color)
                    canvas.rect(legend_x, legend_y - 2, 7, 7, stroke=0, fill=1)
                    canvas.setFillColor(colors.HexColor("#344256"))
                    canvas.setFont("Helvetica", 7)
                    percentage = positive / total * 100
                    legend_text = f"{label[:22]}  {percentage:.1f}%"
                    canvas.drawString(legend_x + 11, legend_y, legend_text)
                    legend_y -= 13
                    if legend_y < 8:
                        break
        else:
            canvas.setFillColor(colors.HexColor("#B45309"))
            canvas.setFont("Helvetica", 8)
            canvas.drawCentredString(
                self.width / 2, self.height / 2,
                f"Unsupported chart type: {chart_type or 'unknown'}"
            )

        if unit:
            canvas.setFillColor(colors.HexColor("#64748B"))
            canvas.setFont("Helvetica", 6.5)
            canvas.drawRightString(
                self.width - 10, 7, f"Units: {str(unit)[:35]}"
            )

        canvas.restoreState()


def create_conversation_pdf(chat, messages):
    """
    Generate a PDF containing the complete conversation, citations,
    timestamps, and saved chart visualizations.

    Args:
        chat: Chat metadata dictionary.
        messages: List of messages in chronological order.

    Returns:
        BytesIO: Generated PDF file.
    """

    buffer = BytesIO()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=20 * mm,
        leftMargin=20 * mm,
        topMargin=20 * mm,
        bottomMargin=20 * mm,
        title="VoltKart Conversation Export",
        author="VoltKart AI Assistant",
    )

    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        "CustomTitle",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=18,
        leading=23,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#173B65"),
        spaceAfter=8,
    )

    subtitle_style = ParagraphStyle(
        "Subtitle",
        parent=styles["Normal"],
        fontSize=9,
        leading=13,
        alignment=TA_CENTER,
        textColor=colors.grey,
        spaceAfter=18,
    )

    role_style = ParagraphStyle(
        "Role",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=10,
        leading=14,
        textColor=colors.HexColor("#176B87"),
        spaceBefore=8,
        spaceAfter=3,
    )

    user_role_style = ParagraphStyle(
        "UserRole",
        parent=role_style,
        textColor=colors.HexColor("#2855A6"),
    )

    assistant_role_style = ParagraphStyle(
        "AssistantRole",
        parent=role_style,
        textColor=colors.HexColor("#16805D"),
    )

    timestamp_style = ParagraphStyle(
        "Timestamp",
        parent=styles["Normal"],
        fontSize=8,
        leading=11,
        textColor=colors.grey,
        spaceAfter=5,
    )

    content_style = ParagraphStyle(
        "MessageContent",
        parent=styles["Normal"],
        fontSize=9.5,
        leading=14,
        alignment=TA_LEFT,
        spaceAfter=7,
        wordWrap="CJK",
    )

    citation_heading_style = ParagraphStyle(
        "CitationHeading",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=8.5,
        leading=12,
        textColor=colors.HexColor("#173B65"),
        spaceBefore=4,
        spaceAfter=4,
    )

    citation_style = ParagraphStyle(
        "Citation",
        parent=styles["Normal"],
        fontSize=8,
        leading=11,
        leftIndent=8,
        textColor=colors.HexColor("#444444"),
        spaceAfter=3,
    )

    citation_query_style = ParagraphStyle(
        "CitationQuery",
        parent=citation_style,
        fontName="Courier",
        fontSize=6.5,
        leading=8,
        wordWrap="CJK",
        leftIndent=12,
    )

    chart_heading_style = ParagraphStyle(
        "ChartHeading",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=9,
        leading=12,
        textColor=colors.HexColor("#173B65"),
        spaceBefore=5,
        spaceAfter=5,
    )

    story = []

    # PDF header
    story.append(
        Paragraph("VoltKart AI Assistant", title_style)
    )

    chat_title = escape(
        str(chat.get("title", "Conversation Export"))
    )

    story.append(
        Paragraph(
            f"Conversation: {chat_title}",
            subtitle_style,
        )
    )

    story.append(
        HRFlowable(
            width="100%",
            thickness=1,
            color=colors.HexColor("#D5DEE8"),
            spaceAfter=12,
        )
    )

    # Conversation messages
    for index, message in enumerate(messages, start=1):
        role = str(message.get("role", "unknown")).lower()
        content = str(message.get("content", ""))

        # Database schema uses `timestamp`; support older `created_at` too.
        timestamp = (
            message.get("timestamp")
            or message.get("created_at")
            or ""
        )

        citations = message.get("citations") or []
        chart_data = message.get("chart_data") or message.get("chart")
        message_sql_query = message.get("sql_query") or ""

        if role == "user":
            role_label = "USER"
            current_role_style = user_role_style
        elif role == "assistant":
            role_label = "ASSISTANT"
            current_role_style = assistant_role_style
        else:
            role_label = role.upper()
            current_role_style = role_style

        story.append(
            Paragraph(
                f"{index}. {role_label}",
                current_role_style,
            )
        )

        if timestamp:
            safe_timestamp = escape(str(timestamp))
            story.append(
                Paragraph(
                    f"Time: {safe_timestamp}",
                    timestamp_style,
                )
            )

        safe_content = escape(content).replace("\n", "<br/>")

        story.append(
            Paragraph(
                safe_content,
                content_style,
            )
        )

        # Include chart directly after the assistant's response.
        if role == "assistant" and isinstance(chart_data, dict):
            story.append(
                KeepTogether([
                    Paragraph(
                        escape(str(chart_data.get("title", "Chart"))),
                        chart_heading_style,
                    ),
                    ConversationChart(chart_data),
                    Spacer(1, 5),
                ])
            )

        # Citations
        if role == "assistant" and citations:
            citation_elements = [
                Paragraph(
                    "Sources / Citations",
                    citation_heading_style,
                )
            ]

            for citation in citations:
                if isinstance(citation, dict):
                    source = citation.get(
                        "source",
                        citation.get("filename", "Unknown source"),
                    )

                    page = citation.get("page")
                    section = citation.get("section")
                    document_date = citation.get("document_date")
                    version_status = citation.get("version_status")
                    citation_query = citation.get("query")
                    excerpt = citation.get("excerpt")
                    match_count = citation.get("match_count")
                    tables = citation.get("tables") or []
                    sql_query = citation.get("executed_query")
                    if not sql_query and citation.get("type") == "database":
                        sql_query = message_sql_query

                    citation_text = escape(str(source))

                    if page:
                        citation_text += (
                            f" | Page: {escape(str(page))}"
                        )

                    if section and section != "unknown":
                        citation_text += (
                            f" | Section: {escape(str(section))}"
                        )

                    if document_date:
                        citation_text += (
                            f" | Date: {escape(str(document_date))}"
                        )

                    if version_status:
                        citation_text += (
                            f" | Version: {escape(str(version_status))}"
                        )

                    if match_count is not None:
                        citation_text += (
                            f" | Matches: {escape(str(match_count))}"
                        )

                    if tables:
                        citation_text += (
                            f" | Tables: {escape(', '.join(map(str, tables)))}"
                        )
                else:
                    citation_text = escape(str(citation))
                    citation_query = ""
                    excerpt = ""
                    sql_query = ""

                citation_elements.append(
                    Paragraph(
                        f"- {citation_text}",
                        citation_style,
                    )
                )

                if citation_query:
                    citation_elements.append(
                        Paragraph(
                            f"Search query: {escape(str(citation_query))}",
                            citation_style,
                        )
                    )

                if excerpt:
                    citation_elements.append(
                        Paragraph(
                            f"Reference: {escape(str(excerpt))}",
                            citation_style,
                        )
                    )

                if sql_query:
                    citation_elements.append(
                        Paragraph(
                            f"SQL: {escape(str(sql_query))}",
                            citation_query_style,
                        )
                    )

            story.extend(citation_elements)

        story.append(Spacer(1, 5))

        story.append(
            HRFlowable(
                width="100%",
                thickness=0.4,
                color=colors.HexColor("#E0E0E0"),
                spaceBefore=3,
                spaceAfter=5,
            )
        )

    # Page number footer
    def add_page_number(canvas, document):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.grey)

        page_number = canvas.getPageNumber()

        canvas.drawCentredString(
            A4[0] / 2,
            10 * mm,
            f"VoltKart AI Assistant | Page {page_number}",
        )

        canvas.restoreState()

    # Build PDF
    doc.build(
        story,
        onFirstPage=add_page_number,
        onLaterPages=add_page_number,
    )

    buffer.seek(0)
    return buffer
