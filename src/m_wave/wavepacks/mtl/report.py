# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
The MTL WavePack's PDF summaries: one template per operation.

Each template is a dataclass holding the RESULT of a run (a ComparisonResult,
an AppendOutcome, or a downloaded file) and turning it into ReportLab
flowables. The logic builds the template; the Reporter writes the PDF.

Page order is the same in every template so reviewers always know where to look:
    status banner -> summary numbers -> findings -> details -> generated files
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from reportlab.platypus import (
    Flowable,
    FrameBreak,
    NextPageTemplate,
    PageBreak,
    Paragraph,
    Spacer,
)

from m_wave.core.reporting.artifacts import Artifact
from m_wave.core.reporting.issues import ReportIssue
from m_wave.core.reporting.pdf.builder import PDFReportTemplate
from m_wave.core.reporting.pdf.components import (
    BottomAligned,
    data_metric_grid,
    data_table,
    empty_state,
    file_table_section,
    issue_table_section,
    note_box,
    on_new_page,
    reviewer_signoff,
    section_heading,
    status_banner,
)
from m_wave.core.reporting.pdf.formatting import shorten_path, thousands
from m_wave.core.reporting.pdf.styles import Sizing, TextStyles
from m_wave.core.reporting.status import RunStatus
from m_wave.wavepacks.mtl.operations.append import AppendOutcome
from m_wave.wavepacks.mtl.operations.compare import ComparisonResult, SecuritySummary

DIFFERENCE_ROWS_SHOWN = 200  # the full list is always in the CSV
SECURITY_ROWS_SHOWN = 200
KEY_ROWS_SHOWN = 300


def _artifact_rows(artifacts: list[Artifact]) -> list[tuple[str, str]]:
    return [(artifact.name, artifact.description) for artifact in artifacts]


def _heading_block(text_styles: TextStyles, title: str) -> list[Flowable]:
    return [
        Spacer(1, Sizing.GAP_HEADING),
        section_heading(text_styles, title),
        Spacer(1, 10),
    ]


def _more_rows_note(
    text_styles: TextStyles, shown: int, total: int, where: str
) -> list[Flowable]:
    if total <= shown:
        return []
    return [
        Spacer(1, Sizing.GAP),
        Paragraph(
            f"Showing the first {thousands(shown)} of {thousands(total)}. "
            f"The full list is in {where}.",
            text_styles.metadata,
        ),
    ]


def _wrappable(setting: str) -> str:
    """Let A(r,w,rd,wd) wrap at commas in narrow table columns."""
    return setting.replace(",", ", ")


# ----------------------------------------------------------------------
# Download
# ----------------------------------------------------------------------
@dataclass
class DownloadReport(PDFReportTemplate):
    stored_path: Path | None = None
    revision: str = ""
    issues: list[ReportIssue] = field(default_factory=list)

    @property
    def metadata_rows(self) -> list[tuple[str, str]]:
        rows = super().metadata_rows
        rows.append(("Stored file", shorten_path(self.stored_path)))
        if self.revision:
            rows.append(("Revision", self.revision))
        return rows

    @property
    def status_message(self) -> str:
        if self.status is RunStatus.PASS:
            return f"The MTL/CMD was downloaded. Revision {self.revision}."
        return "The MTL/CMD could not be downloaded. See the findings below."

    def build_components(self, text_styles: TextStyles, width: float) -> list[Flowable]:
        return [
            status_banner(text_styles, self.status, self.status_message, width),
            *issue_table_section(text_styles, self.issues, width),
        ]


# ----------------------------------------------------------------------
# Compare
# ----------------------------------------------------------------------
@dataclass
class CompareReport(PDFReportTemplate):
    worksheet_name: str = ""
    filter_text: str = ""
    mtl_path: Path | None = None
    pi_builder_path: Path | None = None
    result: ComparisonResult = field(default_factory=ComparisonResult)
    artifacts: list[Artifact] = field(default_factory=list)

    @property
    def metadata_rows(self) -> list[tuple[str, str]]:
        rows = super().metadata_rows
        rows += [
            ("Worksheet", self.worksheet_name or "-"),
            ("Filter", self.filter_text or "None (every row)"),
            ("MTL source", shorten_path(self.mtl_path)),
            ("PI Builder source", shorten_path(self.pi_builder_path)),
        ]
        return rows

    @property
    def status_message(self) -> str:
        result = self.result
        if self.status is RunStatus.PASS:
            message = "The tables matched under the configured comparison rules."
            if not result.security.checking_enabled:
                message += (
                    " Security strings were not checked and need a manual review."
                )
            elif result.security.performed:
                message += (
                    " Security strings matched and satisfied the security matrix."
                )
            return message
        if self.status is RunStatus.FAIL:
            parts = []
            if result.records_differing:
                parts.append(f"{thousands(result.records_differing)} data record(s)")
            if result.security.records_failing:
                parts.append(
                    f"{thousands(result.security.records_failing)} security record(s)"
                )
            if parts:
                return f"{' and '.join(parts)} differ and should be reviewed."
            return "The comparison failed. Review the findings below."
        if self.status is RunStatus.ERRORED:
            return "The comparison did not finish cleanly. Results may be incomplete."
        return "No comparison result was recorded."

    def build_components(self, text_styles: TextStyles, width: float) -> list[Flowable]:
        cover_page = [
            status_banner(text_styles, self.status, self.status_message, width),
            Spacer(1, Sizing.GAP_SECTION),
            *self._summary(text_styles, width),
            FrameBreak(),
            BottomAligned(reviewer_signoff(text_styles), Sizing.SIGNOFF_FRAME_HEIGHT),
            NextPageTemplate("report"),
            PageBreak(),
        ]
        return [
            *cover_page,
            *on_new_page(
                issue_table_section(
                    text_styles,
                    self.result.issues,
                    width,
                    heading="Problems During the Run",
                    no_issues_text="The comparison ran without problems. Any differences "
                    "are listed on the following pages.",
                )
            ),
            *on_new_page(self._column_counts(text_styles, width)),
            *on_new_page(self._differences(text_styles, width)),
            *on_new_page(self._security(text_styles, width)),
            *on_new_page(self._security_differences(text_styles, width)),
            *on_new_page(
                [
                    *file_table_section(
                        text_styles, _artifact_rows(self.artifacts), width
                    ),
                    Spacer(1, Sizing.GAP_SECTION),
                    note_box(text_styles, self._closing_note(), width),
                ]
            ),
        ]

    def _summary(self, text_styles: TextStyles, width: float) -> list[Flowable]:
        result = self.result
        metrics = [
            ("Records compared", thousands(result.records_compared)),
            ("Matching records", thousands(result.records_matching)),
            ("Records differing", thousands(result.records_differing)),
            (
                "Only in MTL / only in PI",
                f"{result.only_in_mtl:,} / {result.only_in_pi:,}",
            ),
        ]
        flowables: list[Flowable] = [
            section_heading(text_styles, "Summary"),
            Spacer(1, Sizing.GAP_SECTION),
            data_metric_grid(text_styles, metrics, width, columns=4),
        ]
        security = result.security
        if security.performed:
            security_metrics = [
                ("Security records checked", thousands(security.records_checked)),
                ("Security records failing", thousands(security.records_failing)),
                ("MTL/CMD vs PI mismatches", thousands(security.mtl_pi_mismatches)),
                ("Matrix failures", thousands(security.matrix_failures)),
            ]
            flowables += [
                Spacer(1, Sizing.GAP),
                data_metric_grid(text_styles, security_metrics, width, columns=4),
            ]
        return flowables

    def _column_counts(self, text_styles: TextStyles, width: float) -> list[Flowable]:
        counts = self.result.column_counts
        if not counts:
            return []
        table = data_table(
            text_styles,
            headers=["Column", "Differences", "Blank in MTL", "Blank in PI"],
            rows=[
                [
                    count.column,
                    thousands(count.difference_count),
                    thousands(count.blank_in_mtl),
                    thousands(count.blank_in_pi),
                ]
                for count in counts
            ],
            width=width,
            column_ratios=[3.0, 1.4, 1.6, 1.6],
            right_aligned=(1, 2, 3),
        )
        return [*_heading_block(text_styles, "Differences by Column"), table]

    def _differences(self, text_styles: TextStyles, width: float) -> list[Flowable]:
        differences = self.result.differences
        heading = _heading_block(text_styles, "Record Differences")
        if not differences:
            return [
                *heading,
                empty_state(text_styles, "No cell differences were found."),
            ]
        shown = differences[:DIFFERENCE_ROWS_SHOWN]
        table = data_table(
            text_styles,
            headers=["Record key", "Column", "MTL value", "PI value"],
            rows=[
                [
                    d.record_key,
                    d.column,
                    d.mtl_value or "(blank)",
                    d.pi_value or "(blank)",
                ]
                for d in shown
            ],
            width=width,
            column_ratios=[1.8, 1.6, 1.6, 1.6],
        )
        where = (
            self.result.differences_csv.name
            if self.result.differences_csv
            else "the CSV"
        )
        return [
            *heading,
            table,
            *_more_rows_note(text_styles, len(shown), len(differences), where),
        ]

    def _security(self, text_styles: TextStyles, width: float) -> list[Flowable]:
        security: SecuritySummary = self.result.security
        heading = _heading_block(text_styles, "Security Strings")
        if not security.checking_enabled:
            return [
                *heading,
                empty_state(
                    text_styles,
                    "Security string checking was turned off. Security columns were "
                    "excluded and must be reviewed by hand.",
                ),
            ]
        if not security.columns:
            return [
                *heading,
                empty_state(text_styles, "This table has no security columns."),
            ]
        rows = [
            ["Security columns", ", ".join(security.columns)],
            ["Security strings compared", thousands(security.strings_checked)],
            ["Records checked", thousands(security.records_checked)],
            ["Records failing", thousands(security.records_failing)],
            [
                "MTL/CMD and PI strings that differ",
                thousands(security.mtl_pi_mismatches),
            ],
            ["PI strings failing the matrix", thousands(security.matrix_failures)],
            ["Strings that could not be read", thousands(security.unreadable_strings)],
        ]
        table = data_table(
            text_styles,
            headers=["Check", "Result"],
            rows=rows,
            width=width,
            column_ratios=[4.0, 2.0],
            right_aligned=(1,),
        )
        return [*heading, table]

    def _security_differences(
        self, text_styles: TextStyles, width: float
    ) -> list[Flowable]:
        differences = self.result.security.differences
        if not differences:
            return []
        shown = differences[:SECURITY_ROWS_SHOWN]
        table = data_table(
            text_styles,
            headers=[
                "Record",
                "Column",
                "Principal",
                "MTL/CMD",
                "PI",
                "Matrix",
                "Finding",
            ],
            rows=[
                [
                    d.record_name,
                    d.column,
                    d.principal,
                    _wrappable(d.mtl_setting),
                    _wrappable(d.pi_setting),
                    _wrappable(d.matrix_setting),
                    Paragraph(d.finding, text_styles.cell_error),
                ]
                for d in shown
            ],
            width=width,
            column_ratios=[1.4, 1.6, 1.4, 1.2, 1.2, 1.2, 1.5],
        )
        return [
            *_heading_block(text_styles, "Security Differences"),
            table,
            *_more_rows_note(
                text_styles,
                len(shown),
                len(differences),
                "compared_security_strings.csv",
            ),
        ]

    def _closing_note(self) -> str:
        note = (
            "This PDF shows a sample so it stays readable. Every difference is in "
            "the generated CSV files listed above, and every step is in journal.log."
        )
        if self.result.security.performed:
            note += " Every compared security permission is in compared_security_strings.csv."
        return note


# ----------------------------------------------------------------------
# Append
# ----------------------------------------------------------------------
@dataclass
class AppendReport(PDFReportTemplate):
    worksheet_name: str = ""
    mtl_path: Path | None = None
    pi_builder_path: Path | None = None
    outcome: AppendOutcome = field(default_factory=AppendOutcome)
    artifacts: list[Artifact] = field(default_factory=list)

    @property
    def rows_handled(self) -> int:
        o = self.outcome
        return (
            o.rows_rejected
            + len(o.inserted_keys)
            + len(o.updated_keys)
            + len(o.unchanged_keys)
        )

    @property
    def metadata_rows(self) -> list[tuple[str, str]]:
        o = self.outcome
        rows = super().metadata_rows
        rows += [
            ("Worksheet", self.worksheet_name or "-"),
            ("MTL source", shorten_path(self.mtl_path)),
            ("PI Builder source", shorten_path(self.pi_builder_path)),
            ("Match keys", ", ".join(o.key_columns) or "-"),
            ("Source revision", o.source_revision or "-"),
            ("Version applied", o.new_version or "-"),
            ("Output file", shorten_path(o.output_path)),
        ]
        return rows

    @property
    def status_message(self) -> str:
        o = self.outcome
        if self.status is RunStatus.PASS:
            if not o.written:
                return "Every PI Builder record already matched the MTL. Nothing was written."
            return (
                f"{thousands(len(o.updated_keys))} rows updated and "
                f"{thousands(len(o.inserted_keys))} rows inserted. The saved copy was "
                "re-opened and verified against the plan."
            )
        if self.status is RunStatus.FAIL:
            if o.written and not o.verified:
                return (
                    "The output file did NOT pass the read-back check and is marked "
                    "DO NOT USE. Review the findings below."
                )
            return (
                "The append was stopped before anything was written. See the findings."
            )
        if self.status is RunStatus.ERRORED:
            return (
                "The append did not finish. Do not use any output file from this run."
            )
        return "No append result was recorded."

    def build_components(self, text_styles: TextStyles, width: float) -> list[Flowable]:
        o = self.outcome
        metrics = [
            ("Rows updated", thousands(len(o.updated_keys))),
            ("Rows inserted", thousands(len(o.inserted_keys))),
            ("Input rows rejected", thousands(o.rows_rejected)),
            ("MTL rows after", thousands(o.rows_in_mtl_after)),
        ]
        cover_page = [
            status_banner(text_styles, self.status, self.status_message, width),
            Spacer(1, Sizing.GAP_SECTION),
            section_heading(text_styles, "Summary"),
            data_metric_grid(text_styles, metrics, width, columns=3),
            FrameBreak(),
            BottomAligned(
                reviewer_signoff(text_styles),
                Sizing.SIGNOFF_FRAME_HEIGHT,
            ),
            NextPageTemplate("report"),
            PageBreak(),
        ]
        return [
            *cover_page,
            *on_new_page(issue_table_section(text_styles, o.issues, width)),
            *on_new_page(self._row_accounting(text_styles, width)),
            *on_new_page(self._changed_keys(text_styles, width)),
            *on_new_page(
                file_table_section(text_styles, _artifact_rows(self.artifacts), width)
            ),
        ]

    def _row_accounting(self, text_styles: TextStyles, width: float) -> list[Flowable]:
        o = self.outcome
        rows = [
            ["PI Builder rows read", thousands(o.rows_in_csv)],
            ["  rejected (blank keys)", thousands(o.rows_rejected)],
            ["  inserted (new records)", thousands(len(o.inserted_keys))],
            ["  updated (values changed)", thousands(len(o.updated_keys))],
            ["  unchanged (already matched)", thousands(len(o.unchanged_keys))],
            [
                "Every PI Builder row accounted for",
                "Yes" if self.rows_handled == o.rows_in_csv else "NO",
            ],
            ["MTL rows before", thousands(o.rows_in_mtl_before)],
            ["MTL rows after", thousands(o.rows_in_mtl_after)],
            ["MTL rows with blank keys (kept as is)", thousands(o.blank_key_mtl_rows)],
            ["Values cleared by the update", thousands(o.cleared_value_count)],
        ]
        table = data_table(
            text_styles,
            headers=["Row accounting", "Count"],
            rows=rows,
            width=width,
            column_ratios=[4.0, 1.4],
            right_aligned=(1,),
        )
        return [*_heading_block(text_styles, "Row Accounting"), table]

    def _changed_keys(self, text_styles: TextStyles, width: float) -> list[Flowable]:
        o = self.outcome
        changed = [("Inserted", key) for key in o.inserted_keys] + [
            ("Updated", key) for key in o.updated_keys
        ]
        if not changed:
            return []
        shown = changed[:KEY_ROWS_SHOWN]
        table = data_table(
            text_styles,
            headers=["Change", "Record key"],
            rows=[[change, key] for change, key in shown],
            width=width,
            column_ratios=[1.0, 5.0],
        )
        return [
            *_heading_block(text_styles, "Changed Records"),
            table,
            *_more_rows_note(
                text_styles, len(shown), len(changed), "row_accounting.csv"
            ),
        ]
