# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
Example WavePack processor: the reference pattern for using the Reporter.

    reporter.journal    what a technical reviewer needs to follow the run
    reporter.artifacts  files a technical reviewer can open (before/after, CSVs)
    reporter.debug      detail only you need when debugging
    reporter.notifier   pop-ups / questions for the person at the screen
    (return value)      the PDF template: the summary for non-technical reviewers

The processor shoould not access Tk widgets. Progress is emitted as plain UIEvent
data through the injected callback. Notification interactions are kept separate.
"""

# stdlib
import csv
from dataclasses import dataclass
from pathlib import Path
from time import sleep

# local
from m_wave.core.reporting.pdf_utils import PDFReportStatus
from m_wave.core.wavepacks.processor import WavePackProcessor
from m_wave.extensions.example.gui_events import (
    EventCountExample,
    EventStatusExample,
)
from m_wave.extensions.example.pdf_template import ExamplePDFReportTemplate


@dataclass(frozen=True)
class ProcessorRequest:
    """
    User inputs/configurations, collected by the GUI.
    Report information payload.
    """

    report_name: str
    file_path: Path


class Processor(WavePackProcessor):
    def _ui_emitter(self, message: str) -> None:
        """
        This example emitter sends a "status string" update event to the GUI.
        """
        self.emit_ui_event(EventStatusExample(message))

    def _read_csv(self, path: Path) -> list[list[str]]:
        with open(path, newline="", encoding="utf-8-sig") as file:
            rows = list(csv.reader(file))
        self.debug.debug("First row: %r", rows[0] if rows else None)
        return rows

    def _make_template(
        self, status: PDFReportStatus, rows: list[list[str]]
    ) -> ExamplePDFReportTemplate:
        """
        Build the PDF from the run process data.
        """
        report = self.reporter.report

        # Assert here to make sure the report has been started before the app
        # attempts to make a PDF report.
        assert report is not None, (
            "The controller must call reporter.start_report() first."
        )

        # Data from the run method shall be compiled here and passed into a pdf template
        # and returned to the main process method, in this instance run().
        # Not necessarily needed, but better to have a dedicated
        return ExamplePDFReportTemplate(
            title=report.name,
            report_id=report.id,
            user=report.user,
            created_date=report.started_at,
            status=status,
            subtitle="Just a little subtitle",
            example_int=len(rows),
            example_str="Rows read from the input file",
            example_list=["this", "is", "a", "example", "list"],
        )

    def run(self, request: ProcessorRequest) -> ExamplePDFReportTemplate:
        """
        Do processing work and return the filled-in PDF template.
        Raise an exception if something unexpected goes wrong. The controller
        catches it and the Reporter produces an ERRORED summary.
        """
        self.journal.title("This is an example WavePack")
        self._ui_emitter("Starting the example process..")

        # STEP 0: simulate long processes
        self._ui_emitter("Simulating an intensive process...")
        self.journal.heading("Step 0: Simulating an intensive process.")
        self.journal.info(
            "It may seem as if the app stalled, but it is just using time.sleep() calls."
        )
        sleep(5)
        self.journal.info("✅ Completed!")

        # STEP 1: read the input
        self._ui_emitter("Reading the input file...")
        self.journal.heading("Step 1: Read the input file")
        self.journal.info(f"File: {request.file_path}")
        self.debug.debug(
            "Resolved input path: %s (exists=%s)",
            request.file_path.resolve(),
            request.file_path.exists(),
        )

        if not request.file_path.exists():
            self.journal.error_banner("Input file not found")
            self.journal.error(f"No file at {request.file_path}")
            return self._make_template(PDFReportStatus.FAIL, rows=[])

        # "Before" snapshot: the file exactly as it was given to us.
        self.reporter.artifacts.copy_in(
            request.file_path,
            f"before_{request.file_path.name}",
            "Input file as received",
        )
        rows = self._read_csv(request.file_path)
        self.journal.info(f"Read {len(rows):,} rows.")

        # reminder: emit_to_ui can also be called wihout the introduction of
        # a class method, as seen here, that updates the integer that holds the
        # row count of the read csv file.
        self.emit_ui_event(EventCountExample(count=len(rows)))

        if not rows:
            go_on = self.reporter.notifier.ask(
                "The file has no rows. Continue anyway?", default=False
            )
            if not go_on:
                self.journal.warning("Stopped by the user: the input file was empty.")
                return self._make_template(PDFReportStatus.FAIL, rows)

        # STEP 2: format
        self._ui_emitter("Formatting the data...")
        self.journal.heading("Step 2: Format the data")
        formatted = [[cell.strip() for cell in row] for row in rows]
        changed = sum(1 for before, after in zip(rows, formatted) if before != after)
        self.journal.info(f"Trimmed spaces in {changed:,} rows.")

        # "After" snapshot: the data as it will be compared.
        self.reporter.artifacts.save_csv(
            "after_formatting.csv", formatted, "Input file after formatting"
        )

        # STEP 3: decide the result
        self._ui_emitter("Preparing the report summary...")
        self.journal.heading("Step 3: Result")
        status = PDFReportStatus.PASS
        self.journal.info(f"Result: {status.label}")
        self._ui_emitter("Processing complete.")
        return self._make_template(status, formatted)
