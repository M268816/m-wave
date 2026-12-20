# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
Reporter: the one object WavePack logic uses for all of its reporting.

    reporter.journal     Journal     technical record for reviewers (journal.log)
    reporter.artifacts   Artifacts   evidence files (CSVs, copies) in artifacts/
    reporter.notifier    Notifier    progress, pop-ups and questions for the user
    reporter.debug       DebugLog    detail only a developer needs
    reporter.report      ReportInfo  title, ID, user, start time and folder of
                                     the run in progress (None between runs)

You rarely call ``start_report`` / ``finish_report`` yourself:
``run_with_report`` in report_run.py does it around your logic function.

Report folder:
    reports/
        (<timestamp>)_<title>/
            journal.log      technical journal
            summary.pdf      non-technical summary
            artifacts/       evidence files
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from m_wave.core.app_info import (
    APP_VERSION,
    CURRENT_USER,
    display_datetime,
    file_timestamp,
    now_local,
)
from m_wave.core.debug_log import DebugLog
from m_wave.core.events import EventQueue
from m_wave.core.notifier import Notifier
from m_wave.core.reporting.artifacts import Artifacts
from m_wave.core.reporting.journal import Journal
from m_wave.core.reporting.pdf.builder import PDFReportTemplate, PdfWriter
from m_wave.core.reporting.status import RunStatus

JOURNAL_FILENAME = "journal.log"
PDF_FILENAME = "summary.pdf"
ARTIFACTS_FOLDER = "artifacts"

_WINDOWS_INVALID_NAME_CHARACTERS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
MAX_TITLE_LENGTH = 80  # keeps nested artifact paths under Windows' 260 characters


def safe_filename(text: str, max_length: int = MAX_TITLE_LENGTH) -> str:
    """
    Make ``text`` usable as one Windows file or folder name: invalid characters
    become '-', spaces become '_', trailing dots and spaces are removed, and
    the result is cut to ``max_length``.
    """
    cleaned = _WINDOWS_INVALID_NAME_CHARACTERS.sub("-", text.strip()).replace(" ", "_")
    cleaned = cleaned[:max_length].rstrip(". _")
    return cleaned or "Not_Named"


@dataclass(frozen=True)
class ReportInfo:
    """Who, what and where for the run in progress."""

    title: str
    subtitle: str
    id: str  # also the report folder name
    user: str
    started_at: datetime
    folder: Path

    @property
    def journal_path(self) -> Path:
        return self.folder / JOURNAL_FILENAME

    @property
    def pdf_path(self) -> Path:
        return self.folder / PDF_FILENAME

    @property
    def artifacts_folder(self) -> Path:
        return self.folder / ARTIFACTS_FOLDER


class Reporter:
    def __init__(
        self, event_queue: EventQueue | None = None, logo_path: Path | None = None
    ) -> None:
        """
        Without an ``event_queue`` (tests, scripts) everything still works:
        journal.log and the PDF are written; pop-ups only reach the DebugLog.
        """
        self.debug = DebugLog()
        self.journal = Journal(event_queue)
        self.artifacts = Artifacts(self.journal)
        self.notifier = Notifier(event_queue, self.journal)
        self.report: ReportInfo | None = None
        self._pdf_writer = PdfWriter(logo_path=logo_path)
        self._started_seconds = 0.0

    @property
    def current_report(self) -> ReportInfo:
        """The running report. Raises if called outside a run (a coding mistake)."""
        if self.report is None:
            raise RuntimeError("No report is running.")
        return self.report

    # ------------------------------------------------------------------
    def start_report(self, title: str, subtitle: str, reports_dir: Path) -> ReportInfo:
        """Create the report folder, open journal.log and write the header."""
        if self.report is not None:
            self.debug.warning("A report was still open: %s", self.report.id)
            self._close_report()

        title = title.strip() or "Not Named"
        started_at = now_local()
        report_id = f"({file_timestamp(started_at)})_{safe_filename(title)}"
        folder = reports_dir / report_id
        folder.mkdir(parents=True, exist_ok=True)
        self.report = ReportInfo(
            title, subtitle, report_id, CURRENT_USER, started_at, folder
        )

        self._started_seconds = time.perf_counter()
        DebugLog.set_run_id(report_id)
        self.journal.open_file(self.report.journal_path)
        self.artifacts.start(self.report.artifacts_folder)
        self.debug.info("===== REPORT STARTED: %s =====", report_id)

        self.journal.title(title)
        self.journal.info(f"Report ID: {report_id}")
        self.journal.info(f"User:      {CURRENT_USER}")
        self.journal.info(f"Version:   M-WAVE {APP_VERSION}")
        self.journal.info(f"Started:   {display_datetime(started_at)}")
        self.journal.info(f"Folder:    {folder}")
        self.journal.divider()
        return self.report

    def finish_report(self, template: PDFReportTemplate) -> Path | None:
        """Save the PDF, write the footer, close journal.log. Returns the PDF path."""
        report = self.current_report
        template.title = report.title
        template.subtitle = report.subtitle
        template.report_id = report.id
        template.user = report.user
        template.created_date = report.started_at

        pdf_path = self._pdf_writer.save(template, report.pdf_path)
        self._write_footer(template.status, pdf_path)
        self._close_report()
        return pdf_path

    # ------------------------------------------------------------------
    def _write_footer(self, status: RunStatus, pdf_path: Path | None) -> None:
        seconds = time.perf_counter() - self._started_seconds
        self.journal.divider()
        self.journal.heading("Report finished")
        self.journal.info(f"Result:    {status.label}")
        if pdf_path is not None:
            self.journal.info(f"Summary:   {pdf_path.name}")
        else:
            self.journal.error(
                "Summary:   the PDF could not be created (see debug log)."
            )

        if self.artifacts.saved:
            self.journal.info(f"Artifacts ({len(self.artifacts.saved)}):")
            for artifact in self.artifacts.saved:
                self.journal.info(f"  - {artifact.name}: {artifact.description}")
        else:
            self.journal.info("Artifacts: none")
        self.journal.info(f"Duration:  {seconds:.1f} s")
        self.journal.divider()

    def _close_report(self) -> None:
        if self.report is not None:
            self.debug.info("===== REPORT FINISHED: %s =====", self.report.id)
        self.journal.close_file()
        self.artifacts.finish()
        self.report = None
        DebugLog.set_run_id(None)
