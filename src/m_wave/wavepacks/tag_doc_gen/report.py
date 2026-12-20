# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""The Tag Document Generator's PDF summary."""

from __future__ import annotations

from dataclasses import dataclass, field

from reportlab.platypus import Flowable, Spacer

from m_wave.core.reporting.pdf.builder import PDFReportTemplate
from m_wave.core.reporting.pdf.components import (
    data_metric_grid,
    data_table,
    empty_state,
    issue_table_section,
    note_box,
    section_heading,
    status_banner,
)
from m_wave.core.reporting.pdf.formatting import shorten_path, thousands
from m_wave.core.reporting.pdf.styles import Sizing, TextStyles
from m_wave.core.reporting.status import RunStatus
from m_wave.wavepacks.tag_doc_gen.models import TagDocOutcome, TagDocRequest


@dataclass
class TagDocReport(PDFReportTemplate):
    request: TagDocRequest | None = None
    outcome: TagDocOutcome = field(default_factory=TagDocOutcome)

    @property
    def metadata_rows(self) -> list[tuple[str, str]]:
        rows = super().metadata_rows
        if self.request is not None:
            rows.append(("Input file", shorten_path(self.request.input_path)))
        return rows

    @property
    def status_message(self) -> str:
        if self.status is RunStatus.PASS:
            return f"{len(self.outcome.documents)} document(s) were generated from the input file."
        if self.status is RunStatus.FAIL:
            return (
                "Nothing was generated because the input or settings were not usable. "
                "Every reason is listed below."
            )
        return super().status_message

    def build_components(self, text_styles: TextStyles, width: float) -> list[Flowable]:
        gap = Spacer(1, Sizing.GAP_SECTION)
        outcome = self.outcome
        parts: list[Flowable] = [
            status_banner(text_styles, self.status, self.status_message, width),
            gap,
            section_heading(text_styles, "Summary"),
            Spacer(1, 10),
            data_metric_grid(
                text_styles,
                [
                    ("Input rows", thousands(outcome.input_rows)),
                    ("Documents", str(len(outcome.documents))),
                    ("Findings", str(len(outcome.issues))),
                ],
                width,
                columns=3,
            ),
        ]
        if self.request is not None:
            parts += [
                gap,
                section_heading(text_styles, "Settings used"),
                Spacer(1, 10),
                data_table(
                    text_styles,
                    headers=["Setting", "Value"],
                    rows=[
                        ("Input file type", self.request.file_type.value),
                        ("Generator", self.request.generator.value),
                        *self.request.settings.as_rows(),
                    ],
                    width=width,
                    column_ratios=[1, 2],
                ),
            ]
        parts += [
            gap,
            section_heading(text_styles, "Generated documents"),
            Spacer(1, 10),
        ]
        if outcome.documents:
            parts.append(
                data_table(
                    text_styles,
                    headers=["Document", "File", "Rows"],
                    rows=[
                        (doc.kind.label, doc.path.name, thousands(doc.rows))
                        for doc in outcome.documents
                    ],
                    width=width,
                    column_ratios=[1.2, 2.5, 0.6],
                    right_aligned=(2,),
                )
            )
        else:
            parts.append(empty_state(text_styles, "No documents were generated."))
        parts += issue_table_section(text_styles, outcome.issues, width)
        parts += [
            gap,
            note_box(
                text_styles,
                "Generated files are in the artifacts folder next to this PDF. "
                "Every step is recorded in journal.log.",
                width,
            ),
        ]
        return parts
