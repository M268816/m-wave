# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    Flowable,
    HRFlowable,
    Image,
    KeepTogether,
    PageBreakIfNotEmpty,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

from m_wave.core.reporting.issues import ReportIssue
from m_wave.core.reporting.pdf.styles import (
    ColorPalette,
    Sizing,
    TextStyles,
    status_colors,
)
from m_wave.core.reporting.status import RunStatus

# ---------------------------------------------------------------------------
# Reusable layout components
#
# Each function returns a flowable (or a short list of them) so a WavePack can
# compose a report body without touching raw ReportLab table styling.
# ---------------------------------------------------------------------------


def _bar_panel(
    content: Sequence[Flowable],
    width: float,
    fill: colors.Color,
    edge: colors.Color,
) -> Table:
    """
    A panel with a solid colored bar down its left edge.

    This is the ReportLab equivalent of ``border-left: 6px solid`` with a
    tinted background. The bar is its own table cell rather than a drawn line,
    so it never bleeds outside the panel.
    """
    bar_width = Sizing.BAR_WIDTH

    panel = Table(
        [["", list(content)]],
        colWidths=[bar_width, width - bar_width],
    )

    panel.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, 0), edge),
                ("BACKGROUND", (1, 0), (1, 0), fill),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (0, 0), 0),
                ("RIGHTPADDING", (0, 0), (0, 0), 0),
                ("TOPPADDING", (0, 0), (0, 0), 0),
                ("BOTTOMPADDING", (0, 0), (0, 0), 0),
                ("LEFTPADDING", (1, 0), (1, 0), 16),
                ("RIGHTPADDING", (1, 0), (1, 0), 16),
                ("TOPPADDING", (1, 0), (1, 0), 13),
                ("BOTTOMPADDING", (1, 0), (1, 0), 13),
            ]
        )
    )

    return panel


def report_header(
    text_styles: TextStyles,
    title: str,
    subtitle: str | None,
    metadata: Sequence[tuple[str, str]],
    width: float,
    logo_path: Path | None = None,
) -> list[Flowable]:
    """
    The report masthead: title, optional subtitle, metadata lines, and the
    accent rule that closes the block.
    """
    block: list[Flowable] = [Paragraph(escape(title), text_styles.title)]

    if subtitle:
        block.append(Spacer(1, 5))
        block.append(Paragraph(escape(subtitle), text_styles.subtitle))

    if metadata:
        block.append(Spacer(1, 15))
        for label, value in metadata:
            block.append(Paragraph(escape(f"{label}: {value}"), text_styles.metadata))

    if logo_path is not None and logo_path.exists():
        logo = _scaled_image(logo_path, target_width=32 * mm)
        header = Table(
            [[block, logo]],
            colWidths=[width - 30 * mm, 30 * mm],
        )
        header.setStyle(
            TableStyle(
                [
                    ("VALIGN", (0, 0), (0, 0), "TOP"),
                    ("VALIGN", (1, 0), (1, 0), "TOP"),
                    ("ALIGN", (1, 0), (1, 0), "RIGHT"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 0),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                    ("TOPPADDING", (0, 0), (-1, -1), 0),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                ]
            )
        )
        elements: list[Flowable] = [header]
    else:
        elements = list(block)

    elements.append(Spacer(1, 14))
    elements.append(
        HRFlowable(
            width="100%",
            thickness=Sizing.ACCENT_RULE,
            color=ColorPalette.ACCENT,
            spaceBefore=0,
            spaceAfter=0,
        )
    )
    elements.append(Spacer(1, 22))

    return elements


def status_banner(
    text_styles: TextStyles,
    status: RunStatus,
    message: str,
    width: float,
) -> Flowable:
    """The PASS / FAIL / ERRORED panel at the top of every report."""
    palette = status_colors(status)
    label_style = ParagraphStyle(
        name=f"StatusLabel-{status.value}",
        parent=text_styles.status_label,
        textColor=palette.text,
    )
    body_style = ParagraphStyle(
        name=f"StatusBody-{status.value}",
        parent=text_styles.status_body,
        textColor=palette.text,
    )

    content = [
        Paragraph(status.label, label_style),
        Spacer(1, 3),
        Paragraph(message, body_style),
    ]

    return _bar_panel(content, width, palette.fill, palette.edge)


def data_metric_grid(
    text_styles: TextStyles,
    metrics: Sequence[tuple[str, str]],
    width: float,
    columns: int = 3,
) -> Flowable:
    """
    A row of metric cards: small uppercase label above a large value, with the
    accent rule across the top of each card.

    Explicit gap columns create the visual separation, because cell padding
    would sit inside the card background rather than between the cards.
    """
    if not metrics:
        return Spacer(1, 0)

    columns = max(1, min(columns, len(metrics)))
    gap = 10
    card_width = (width - gap * (columns - 1)) / columns

    def card(label: str, value: str) -> Table:
        inner = Table(
            [
                [Paragraph(label.upper(), text_styles.metric_label)],
                [Paragraph(value, text_styles.metric_value)],
            ],
            colWidths=[card_width],
        )
        inner.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), ColorPalette.PANEL),
                    (
                        "LINEABOVE",
                        (0, 0),
                        (-1, 0),
                        Sizing.METRIC_RULE,
                        ColorPalette.ACCENT,
                    ),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 12),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 12),
                    ("TOPPADDING", (0, 0), (-1, 0), 12),
                    ("BOTTOMPADDING", (0, 0), (-1, 0), 2),
                    ("TOPPADDING", (0, 1), (-1, 1), 0),
                    ("BOTTOMPADDING", (0, 1), (-1, 1), 12),
                ]
            )
        )
        return inner

    rows: list[list] = []
    widths: list[float] = []

    for index in range(0, len(metrics), columns):
        chunk = list(metrics[index : index + columns])
        row: list = []
        for position, (label, value) in enumerate(chunk):
            if position:
                row.append("")
            row.append(card(label, value))
        while len(row) < columns * 2 - 1:
            row.append("")
        rows.append(row)

    for position in range(columns):
        if position:
            widths.append(gap)
        widths.append(card_width)

    grid = Table(rows, colWidths=widths, rowHeights=None)
    grid.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), gap),
            ]
        )
    )

    return grid


def section_heading(text_styles: TextStyles, text: str) -> Flowable:
    """A section heading with the hairline rule beneath it."""
    heading = Table(
        [[Paragraph(text, text_styles.heading)]],
    )
    heading.setStyle(
        TableStyle(
            [
                ("LINEBELOW", (0, 0), (-1, -1), 2, ColorPalette.RULE),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    return heading


def reviewer_signoff(text_styles: TextStyles) -> Flowable:
    """A section heading with the hairline rule beneath it."""
    signoff = Table(
        [
            [Paragraph("Reviewed By / Date:", text_styles.subtitle), "", "", ""],
        ],
    )
    signoff.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, 0), 1, colors.black),
                ("LINEBELOW", (0, 0), (-1, -1), 1.5, ColorPalette.INK),
                ("SPAN", (1, 0), (-1, 0)),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    note = Table(
        [
            [
                Paragraph(
                    "By signing this cover page, I confirm that I have reviewed the "
                    "complete report, including all pages that follow, and approve it "
                    "for its intended use. This signature applies to the report as a "
                    "whole; page-by-page signatures or initials are not required.",
                    text_styles.note,
                )
            ]
        ]
    )
    note.setStyle(
        TableStyle(
            [
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
            ]
        )
    )
    inner = Table([[signoff], [note]])
    inner.setStyle(
        TableStyle(
            [
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 1),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
            ]
        )
    )

    return inner


def data_table(
    text_styles: TextStyles,
    headers: Sequence[str],
    rows: Sequence[Sequence[str | Paragraph]],
    width: float,
    column_ratios: Sequence[float] | None = None,
    right_aligned: Sequence[int] = (),
) -> Flowable:
    """
    A standard report table: brand-filled header row, hairline row borders,
    zebra striping, and a header that repeats on every page it spans.
    """
    if column_ratios is None:
        column_ratios = [1.0] * len(headers)

    total = sum(column_ratios)
    col_widths = [width * ratio / total for ratio in column_ratios]

    header_cells = [
        Paragraph(
            text,
            text_styles.table_header_right
            if index in right_aligned
            else text_styles.table_header,
        )
        for index, text in enumerate(headers)
    ]

    body_rows: list[list] = []
    for row in rows:
        cells: list = []
        for index, value in enumerate(row):
            if isinstance(value, Paragraph):
                cells.append(value)
            else:
                style = (
                    text_styles.cell_number
                    if index in right_aligned
                    else text_styles.cell
                )
                # escape(): ReportLab reads < > & as markup; data may contain them.
                cells.append(Paragraph(escape(str(value)), style))
        body_rows.append(cells)

    table = Table(
        [header_cells, *body_rows],
        colWidths=col_widths,
        repeatRows=1,
    )

    commands = [
        ("BACKGROUND", (0, 0), (-1, 0), ColorPalette.BRAND),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), Sizing.CELL_PAD_X),
        ("RIGHTPADDING", (0, 0), (-1, -1), Sizing.CELL_PAD_X),
        ("TOPPADDING", (0, 0), (-1, -1), Sizing.CELL_PAD_Y),
        ("BOTTOMPADDING", (0, 0), (-1, -1), Sizing.CELL_PAD_Y),
        ("LINEBELOW", (0, 0), (-1, -1), 1, ColorPalette.RULE),
    ]

    # Zebra striping. Row 0 is the header, so the first body row is row 1 and
    # the "even" rows of the original CSS are the odd ReportLab row indexes.
    for offset in range(len(body_rows)):
        if offset % 2 == 1:
            row_index = offset + 1
            commands.append(
                ("BACKGROUND", (0, row_index), (-1, row_index), ColorPalette.ZEBRA)
            )

    table.setStyle(TableStyle(commands))
    return table


def page_break() -> Flowable:
    """
    Start the next element on a new page.

    Skipped when the current page is still empty, so consecutive breaks or a
    break after an omitted section never produce a blank page.
    """
    return PageBreakIfNotEmpty()


def on_new_page(section: Sequence[Flowable]) -> list[Flowable]:
    """
    Place a section at the top of a new page.

    Returns an empty list for an empty section, so optional sections add no
    break. Leading spacers are dropped; they only make sense below other
    content, not at the top of a page.
    """
    elements = list(section)
    while elements and isinstance(elements[0], Spacer):
        elements.pop(0)

    if not elements:
        return []
    return [page_break(), *elements]


def note_box(text_styles: TextStyles, text: str, width: float) -> Flowable:
    """A muted advisory panel, used for caveats and pointers to other files."""
    return _bar_panel(
        [Paragraph(text, text_styles.note)],
        width,
        ColorPalette.PANEL,
        ColorPalette.NOTE_EDGE,
    )


def empty_state(text_styles: TextStyles, text: str) -> Flowable:
    """
    The message shown where a table would be if there were no rows.
    """
    return Paragraph(text, text_styles.body)


def _scaled_image(path: Path, target_width: float) -> Image:
    """
    Load an image and scale it proportionally to a target width.

    Dimensions are always computed from the real pixel size, so a replacement
    logo or a differently sized chart cannot overflow the frame.
    """
    from reportlab.lib.utils import ImageReader

    reader = ImageReader(str(path))
    pixel_width, pixel_height = reader.getSize()
    scale = target_width / float(pixel_width)

    return Image(
        str(path),
        width=target_width,
        height=pixel_height * scale,
    )


def chart_image(path: Path, width: float) -> Flowable:
    """Embed a generated chart, scaled to the frame width."""
    return _scaled_image(path, target_width=width)


def issue_table_section(
    text_styles: TextStyles,
    issues: Sequence[ReportIssue],
    width: float,
    heading: str = "Findings",
    no_issues_text: str = "No problems were found.",
) -> list[Flowable]:
    """
    The standard findings table: Check | What was found | Severity.
    Every WavePack uses this, so every PDF lists problems the same way.
    """
    title = section_heading(text_styles, heading)
    if not issues:
        return [
            Spacer(1, Sizing.GAP_HEADING),
            KeepTogether(
                [title, Spacer(1, 10), empty_state(text_styles, no_issues_text)]
            ),
        ]

    rows = [
        [
            issue.check,
            issue.detail,
            Paragraph(issue.severity.label, text_styles.severity_style(issue.severity)),
        ]
        for issue in issues
    ]
    table = data_table(
        text_styles,
        headers=["Check", "What was found", "Severity"],
        rows=rows,
        width=width,
        column_ratios=[1.8, 4.2, 1.0],
    )
    return [Spacer(1, Sizing.GAP_HEADING), title, Spacer(1, 10), table]


def file_table_section(
    text_styles: TextStyles,
    files: Sequence[tuple[str, str]],
    width: float,
    heading: str = "Generated Files",
) -> list[Flowable]:
    """A table of (file name, what it contains). Empty list when there are none."""
    if not files:
        return []
    table = data_table(
        text_styles,
        headers=["File", "What it contains"],
        rows=[[name, description] for name, description in files],
        width=width,
        column_ratios=[2.2, 4.0],
    )
    return [
        Spacer(1, Sizing.GAP_HEADING),
        section_heading(text_styles, heading),
        Spacer(1, 10),
        table,
    ]


class BottomAligned(Flowable):
    """Fill a reserved frame and draw its content at the frame's bottom."""

    def __init__(self, content: Flowable, frame_height: float) -> None:
        super().__init__()
        self.content = content
        self.frame_height = frame_height

    def wrap(self, avail_width: float, avail_height: float) -> tuple[float, float]:
        _, content_height = self.content.wrap(avail_width, self.frame_height)

        if content_height > self.frame_height:
            raise ValueError(
                "Sign-off content is taller than its reserved frame. "
                "Increase Sizing.SIGNOFF_FRAME_HEIGHT."
            )

        self.width = avail_width
        self.height = self.frame_height
        return self.width, self.height

    def draw(self) -> None:
        # The wrapper fills the frame. Drawing its content at y=0 puts it
        # against the frame's bottom edge.
        self.content.drawOn(self.canv, 0, 0)
