# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
run_with_report: the "run boundary". Wraps one WavePack logic function in a
report folder, so the logic only has to do its job and return a PDF template.

    def run_profile(reporter: Reporter, request: ProfileRequest) -> ProfileReport:
        reporter.journal.info("...")
        return ProfileReport(status=RunStatus.PASS, ...)

    outcome = run_with_report(
        reporter,
        title="Profile of tags.csv",
        subtitle="CSV Profile",
        reports_dir=APP_PATHS.reports_dir,
        build_report=lambda reporter: run_profile(reporter, request),
    )

What it guarantees:
    * the report folder, journal header and footer are always written
    * if ``build_report`` raises anything, an ERRORED PDF is saved with the
      exception text, the traceback goes to the debug log, and the outcome
      says ERRORED. The exception does not escape.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from m_wave.core.reporting.pdf.builder import PDFReportTemplate
from m_wave.core.reporting.pdf.error_report import ErrorReport
from m_wave.core.reporting.reporter import Reporter
from m_wave.core.reporting.status import RunStatus


@dataclass(frozen=True)
class RunOutcome:
    status: RunStatus
    report_folder: Path | None
    pdf_path: Path | None
    error_text: str | None = None  # set when the run stopped with an exception

    @property
    def summary_text(self) -> str:
        """A short message for the end-of-run pop-up."""
        lines = [f"Result: {self.status.label}"]
        if self.error_text:
            lines.append(
                f"\nThe run stopped with an unexpected error:\n{self.error_text}"
            )
        if self.report_folder is not None:
            lines.append(f"\nResults saved to:\n{self.report_folder.name}")
        return "\n".join(lines)


def run_with_report(
    reporter: Reporter,
    title: str,
    subtitle: str,
    reports_dir: Path,
    build_report: Callable[[Reporter], PDFReportTemplate],
) -> RunOutcome:
    report = reporter.start_report(title, subtitle, reports_dir)
    try:
        template = build_report(reporter)
    except Exception as error:  # noqa: BLE001 - this IS the run boundary
        error_text = f"{type(error).__name__}: {error}"
        reporter.debug.error("Run stopped by an unexpected error", error=error)
        reporter.journal.error_banner("Run stopped by an unexpected error")
        reporter.journal.error(error_text)
        reporter.journal.error("The full traceback is in the debug log.")
        pdf_path = reporter.finish_report(ErrorReport(error_text=error_text))
        return RunOutcome(RunStatus.ERRORED, report.folder, pdf_path, error_text)

    pdf_path = reporter.finish_report(template)
    return RunOutcome(template.status, report.folder, pdf_path)
