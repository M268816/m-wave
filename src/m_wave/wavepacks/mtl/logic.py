# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
The MTL WavePack's logic: one function per operation. No tkinter.

Each function runs on the worker thread, inside ``run_with_report``:

    run_compare(reporter, request)  -> CompareReport
    run_append(reporter, request)   -> AppendReport
    run_download(reporter, request) -> DownloadReport

The pattern in every function:
    1. write the run header to the journal (who, what, which config)
    2. do the steps; a step that cannot go on raises RunStopped
    3. catch RunStopped ONCE, add its issue, and set the status
    4. return the report template (the Reporter turns it into the PDF)

Anything unexpected is NOT caught here: it reaches run_with_report, which
writes an ERRORED PDF with the error text.
"""

from __future__ import annotations

from m_wave.core.reporting.issues import RunStopped
from m_wave.core.reporting.reporter import Reporter
from m_wave.core.reporting.status import RunStatus
from m_wave.wavepacks.mtl.config import MtlConfig, TableContext, load_mtl_config
from m_wave.wavepacks.mtl.models import STORED_DOCUMENTS_DIR, MtlRequest
from m_wave.wavepacks.mtl.operations.append import AppendOutcome, AppendRun
from m_wave.wavepacks.mtl.operations.compare import ComparisonResult, TableComparison
from m_wave.wavepacks.mtl.operations.download import MtlDownloader
from m_wave.wavepacks.mtl.operations.inputs import (
    read_last_revision,
    read_mtl_table,
    read_pi_builder_csv,
)
from m_wave.wavepacks.mtl.operations.prepare import prepare_tables
from m_wave.wavepacks.mtl.report import AppendReport, CompareReport, DownloadReport


# ----------------------------------------------------------------------
# Shared steps
# ----------------------------------------------------------------------
def _journal_run_header(
    reporter: Reporter, request: MtlRequest, config: MtlConfig
) -> None:
    journal = reporter.journal
    report = reporter.current_report
    journal.title(f"{request.operation.subtitle.upper()}: {request.worksheet_name}")
    journal.subtitle(
        f"STARTED BY {report.user} ON {report.started_at:%d-%b-%Y %H:%M:%S}"
    )
    journal.info(f"MTL file:        {request.mtl_path}")
    journal.info(f"PI Builder file: {request.pi_builder_path}")
    journal.info(f"Config file:     {config.source_path}")
    journal.info(f"Config SHA-256:  {config.source_sha256}")


def _table_for(config: MtlConfig, request: MtlRequest) -> TableContext:
    table = config.table_context(request.worksheet_name)
    if not table.worksheet.can_compare:
        raise RunStopped(
            "Worksheet support",
            f'"{request.worksheet_name}" is not set up for comparison yet '
            "(can_compare is false in mtl_config.json).",
        )
    return table


def _require_files(request: MtlRequest) -> None:
    for label, path in (
        ("MTL/CMD", request.mtl_path),
        ("PI Builder CSV", request.pi_builder_path),
    ):
        if path is None or not path.is_file():
            raise RunStopped(
                "Selecting files", f"The {label} file was not found: {path}"
            )


def _stop(reporter: Reporter, stop: RunStopped) -> None:
    reporter.journal.error_banner("RUN STOPPED")
    reporter.journal.error(stop.issue.detail)


# ----------------------------------------------------------------------
# Compare
# ----------------------------------------------------------------------
def run_compare(reporter: Reporter, request: MtlRequest) -> CompareReport:
    config = load_mtl_config()
    _journal_run_header(reporter, request, config)
    journal = reporter.journal
    journal.info(f"Filter:          {request.filter_text or '(none)'}")
    journal.info(f"Check security:  {'yes' if request.check_security else 'no'}")

    result = ComparisonResult()
    try:
        _require_files(request)
        table = _table_for(config, request)
        assert request.mtl_path and request.pi_builder_path  # checked above

        journal.heading("Reading the MTL table")
        reporter.notifier.progress("Reading the MTL table...", 10)
        mtl_raw = read_mtl_table(request.mtl_path, table)
        journal.info(f"MTL rows: {len(mtl_raw):,}, columns: {len(mtl_raw.columns):,}")

        journal.heading("Reading the PI Builder CSV")
        reporter.notifier.progress("Reading the PI Builder CSV...", 30)
        pi_raw = read_pi_builder_csv(request.pi_builder_path, table, reporter)
        journal.info(
            f"PI Builder rows: {len(pi_raw):,}, columns: {len(pi_raw.columns):,}"
        )

        reporter.notifier.progress("Formatting, filtering and sorting...", 50)
        prepared = prepare_tables(mtl_raw, pi_raw, table, reporter, request.filter_text)

        journal.heading("Comparing")
        reporter.notifier.progress("Comparing...", 75)
        result = TableComparison(table, reporter).run(
            prepared.mtl, prepared.pi_builder, request.check_security
        )
    except RunStopped as stop:
        _stop(reporter, stop)
        result.issues.append(stop.issue)
        result.status = RunStatus.ERRORED

    reporter.notifier.progress("Writing the report...", 95)
    return CompareReport(
        status=result.status,
        worksheet_name=request.worksheet_name,
        filter_text=request.filter_text,
        mtl_path=request.mtl_path,
        pi_builder_path=request.pi_builder_path,
        result=result,
        artifacts=list(reporter.artifacts.saved),
    )


# ----------------------------------------------------------------------
# Append
# ----------------------------------------------------------------------
def read_checked_revision(request: MtlRequest) -> str:
    """The workbook's own revision; it must match the one shown on screen."""
    assert request.mtl_path is not None
    try:
        revision = read_last_revision(request.mtl_path)
    except ValueError as error:
        raise RunStopped("Reading the MTL revision", str(error)) from error
    shown = (request.expected_revision or "").strip()
    if shown and shown != revision:
        raise RunStopped(
            "Checking the MTL revision",
            f"The revision shown in M-WAVE ({shown}) does not match the selected "
            f"workbook ({revision}). Select the file again, or import the MTL again.",
        )
    return revision


def run_append(reporter: Reporter, request: MtlRequest) -> AppendReport:
    config = load_mtl_config()
    _journal_run_header(reporter, request, config)
    journal = reporter.journal
    journal.info("The full PI Builder CSV is appended. Filters are not used.")
    journal.info("The original MTL is never changed; a verified COPY is written.")

    outcome = AppendOutcome()
    status = RunStatus.NONE
    try:
        _require_files(request)
        table = _table_for(config, request)
        assert request.mtl_path and request.pi_builder_path
        reporter.notifier.progress("Checking MTL Revision...", 5.0)
        revision = read_checked_revision(request)
        journal.info(f"Source MTL revision (read from the file): {revision}")

        append = AppendRun(
            table,
            config.document_number,
            reporter,
            read_mtl_table=read_mtl_table,
            read_csv=read_pi_builder_csv,
        )
        outcome = append.outcome
        append.run(request.mtl_path, request.pi_builder_path, revision)
        if outcome.written and not outcome.verified:
            status = RunStatus.FAIL
        else:
            status = RunStatus.PASS
    except RunStopped as stop:
        _stop(reporter, stop)
        journal.error("NOTHING WAS WRITTEN TO THE MTL.")
        outcome.issues.append(stop.issue)
        status = RunStatus.FAIL

    journal.subtitle(f"APPEND RESULT: {status.label}")
    return AppendReport(
        status=status,
        worksheet_name=request.worksheet_name,
        mtl_path=request.mtl_path,
        pi_builder_path=request.pi_builder_path,
        outcome=outcome,
        artifacts=list(reporter.artifacts.saved),
    )


# ----------------------------------------------------------------------
# Download
# ----------------------------------------------------------------------
def run_download(reporter: Reporter, request: MtlRequest) -> DownloadReport:
    config = load_mtl_config()
    journal = reporter.journal
    journal.title("IMPORTING THE MTL/CMD FROM MANGO")
    journal.info(f"Document number: {config.document_number}")

    downloader = MtlDownloader(
        reporter,
        download_url=config.download_url,
        document_number=config.document_number,
        stored_documents_dir=STORED_DOCUMENTS_DIR,
    )
    try:
        downloaded = downloader.download()
        try:
            revision = read_last_revision(downloaded.stored_path)
        except ValueError as error:
            raise RunStopped("Reading the MTL revision", str(error)) from error
    except RunStopped as stop:
        _stop(reporter, stop)
        return DownloadReport(status=RunStatus.FAIL, issues=[stop.issue])

    journal.subtitle("MTL/CMD DOWNLOADED")
    journal.info(f"Revision: {revision}")
    return DownloadReport(
        status=RunStatus.PASS, stored_path=downloaded.stored_path, revision=revision
    )
