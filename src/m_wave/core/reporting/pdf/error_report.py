# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
ErrorReport: the ready-made PDF for a run that stopped with an unexpected
error. The run boundary (report_run.py) uses it, so no WavePack needs its own.
"""

from __future__ import annotations

from dataclasses import dataclass
from xml.sax.saxutils import escape

from reportlab.platypus import Flowable, Spacer

from m_wave.core.reporting.pdf.builder import PDFReportTemplate
from m_wave.core.reporting.pdf.components import (
    note_box,
    section_heading,
    status_banner,
)
from m_wave.core.reporting.pdf.styles import Sizing, TextStyles
from m_wave.core.reporting.status import RunStatus


@dataclass
class ErrorReport(PDFReportTemplate):
    """``error_text`` is shown to the reviewer: "<ErrorType>: <message>"."""

    status: RunStatus = RunStatus.ERRORED
    error_text: str = ""

    @property
    def status_message(self) -> str:
        return (
            "The process stopped before it finished. "
            "No result is available for this run."
        )

    def build_components(self, text_styles: TextStyles, width: float) -> list[Flowable]:
        return [
            status_banner(text_styles, self.status, self.status_message, width),
            Spacer(1, Sizing.GAP_SECTION),
            section_heading(text_styles, "What happened"),
            Spacer(1, 10),
            note_box(text_styles, escape(self.error_text or "Unknown error."), width),
            Spacer(1, Sizing.GAP_SECTION),
            note_box(
                text_styles,
                "Technical details are in journal.log in the same folder as this "
                "PDF, and in the M-WAVE debug log. Please send both with a "
                "support request.",
                width,
            ),
        ]
