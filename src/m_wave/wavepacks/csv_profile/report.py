"""The CSV Profile WavePack's PDF summary."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from reportlab.platypus import Flowable, FrameBreak, NextPageTemplate, PageBreak, Spacer

from m_wave.core.reporting.issues import ReportIssue
from m_wave.core.reporting.pdf.builder import PDFReportTemplate
from m_wave.core.reporting.pdf.components import (
    BottomAligned,
    data_metric_grid,
    data_table,
    issue_table_section,
    on_new_page,
    reviewer_signoff,
    section_heading,
    status_banner,
)
from m_wave.core.reporting.pdf.formatting import shorten_path, thousands
from m_wave.core.reporting.pdf.styles import Sizing, TextStyles
from m_wave.core.reporting.status import RunStatus


@dataclass(frozen=True)
class ColumnProfile:
    name: str
    blank_count: int
    distinct_count: int
    longest_value: int


@dataclass
class ProfileReport(PDFReportTemplate):
    csv_path: Path | None = None
    key_column: str = ""
    row_count: int = 0
    duplicate_keys: int = 0
    blank_keys: int = 0
    columns: list[ColumnProfile] = field(default_factory=list)
    issues: list[ReportIssue] = field(default_factory=list)

    @property
    def metadata_rows(self) -> list[tuple[str, str]]:
        rows = super().metadata_rows
        rows.append(("CSV file", shorten_path(self.csv_path)))
        rows.append(("Key column", self.key_column or "-"))
        return rows

    @property
    def status_message(self) -> str:
        if self.status is RunStatus.PASS:
            return f"Every {self.key_column} value is present and unique."
        return super().status_message

    def build_components(self, text_styles: TextStyles, width: float) -> list[Flowable]:
        metrics = [
            ("Rows", thousands(self.row_count)),
            ("Columns", thousands(len(self.columns))),
            ("Duplicate keys", thousands(self.duplicate_keys)),
            ("Blank keys", thousands(self.blank_keys)),
        ]
        parts: list[Flowable] = [
            status_banner(text_styles, self.status, self.status_message, width),
            Spacer(1, Sizing.GAP_SECTION),
            data_metric_grid(text_styles, metrics, width, columns=3),
            FrameBreak(),
            BottomAligned(
                reviewer_signoff(text_styles),
                Sizing.SIGNOFF_FRAME_HEIGHT,
            ),
            NextPageTemplate("report"),
            PageBreak(),
            *on_new_page(issue_table_section(text_styles, self.issues, width)),
        ]
        if self.columns:
            parts.extend(
                on_new_page(
                    [
                        Spacer(1, Sizing.GAP_HEADING),
                        section_heading(text_styles, "Columns"),
                        Spacer(1, 10),
                        data_table(
                            text_styles,
                            headers=["Column", "Blank", "Distinct", "Longest"],
                            rows=[
                                [
                                    c.name,
                                    thousands(c.blank_count),
                                    thousands(c.distinct_count),
                                    str(c.longest_value),
                                ]
                                for c in self.columns
                            ],
                            width=width,
                            column_ratios=[3, 1, 1, 1],
                            right_aligned=(1, 2, 3),
                        ),
                    ]
                )
            )
        return parts
