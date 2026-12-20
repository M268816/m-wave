# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
One Tag Document Generator run. No tkinter. Runs on the worker thread inside
``run_with_report``:

    run_tag_docs(reporter, request, config) -> TagDocReport

Status rules:
    PASS     every requested document was written
    FAIL     the input or settings were unusable; nothing was generated,
             and the PDF lists every reason
    ERRORED  an unexpected exception; run_with_report writes that PDF
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from m_wave.core.reporting.issues import ReportIssue
from m_wave.core.reporting.reporter import Reporter, safe_filename
from m_wave.core.reporting.status import RunStatus
from m_wave.wavepacks.tag_doc_gen.config import TDGConfig
from m_wave.wavepacks.tag_doc_gen.models import (
    DocumentKind,
    GeneratedDocument,
    TagDocOutcome,
    TagDocRequest,
    TagFileType,
)
from m_wave.wavepacks.tag_doc_gen.operations.generators import (
    GENERATORS,
    validate_input,
)
from m_wave.wavepacks.tag_doc_gen.report import TagDocReport


class NothingGenerated(Exception):
    """The input or settings are unusable. Carries every reason, for the PDF."""

    def __init__(self, issues: list[ReportIssue]) -> None:
        super().__init__("; ".join(issue.detail for issue in issues))
        self.issues = issues


def run_tag_docs(
    reporter: Reporter, request: TagDocRequest, config: TDGConfig
) -> TagDocReport:
    outcome = TagDocOutcome()
    journal = reporter.journal

    journal.title("TAG DOCUMENT GENERATOR")
    journal.info(f"Input file:  {request.input_path}")
    journal.info(f"File type:   {request.file_type.value}")
    journal.info(f"Generating:  {request.generator.value}")
    for label, value in request.settings.as_rows():
        journal.info(f"{label + ':':<17}{value}")

    status = RunStatus.PASS
    try:
        frame = read_input(reporter, request)
        outcome.input_rows = len(frame)
        check_request(reporter, request, frame, config)
        generate_documents(reporter, request, frame, config, outcome)
        journal.subtitle(f"{len(outcome.documents)} DOCUMENT(S) GENERATED")
    except NothingGenerated as stop:
        journal.error_banner("NOTHING WAS GENERATED")
        for issue in stop.issues:
            journal.error(f"{issue.check}: {issue.detail}")
        outcome.issues.extend(stop.issues)
        status = RunStatus.FAIL

    return TagDocReport(status=status, request=request, outcome=outcome)


# ----------------------------------------------------------------------
# Steps
# ----------------------------------------------------------------------
def read_input(reporter: Reporter, request: TagDocRequest) -> pd.DataFrame:
    reporter.journal.heading("Step 1: Read the input file")
    path = request.input_path
    if not path.is_file():
        raise NothingGenerated([ReportIssue("Input file not found", str(path))])

    # Strings only, blanks stay blank: values are written back exactly as typed
    # (no 0100 -> 100, no "nan").
    try:
        frame = pd.read_csv(path, dtype=str, keep_default_na=False)
    except (UnicodeDecodeError, pd.errors.ParserError) as error:
        raise NothingGenerated(
            [ReportIssue("Input file unreadable", f"{path.name}: {error}")]
        ) from error

    reporter.artifacts.copy_in(
        path,
        f"{file_prefix(request)}-Original.csv",
        "The input file exactly as received",
    )
    reporter.journal.info(f"Read {len(frame):,} rows and {len(frame.columns)} columns.")
    return frame


def check_request(
    reporter: Reporter, request: TagDocRequest, frame: pd.DataFrame, config: TDGConfig
) -> None:
    reporter.journal.heading("Step 2: Check the settings and the input")
    if not request.documents:
        raise NothingGenerated(
            [ReportIssue("Nothing selected", "Choose a document to generate.")]
        )
    issues = request.settings.problems() + validate_input(
        frame, request.file_type, request.documents, config
    )
    if issues:
        raise NothingGenerated(issues)
    reporter.journal.info("✅ Settings and input are usable.")


def generate_documents(
    reporter: Reporter,
    request: TagDocRequest,
    frame: pd.DataFrame,
    config: TDGConfig,
    outcome: TagDocOutcome,
) -> None:
    reporter.journal.heading("Step 3: Generate the documents")
    rows = frame.to_dict("records")
    for number, kind in enumerate(request.documents, start=1):
        reporter.notifier.progress(
            f"Generating {kind.label}", number / len(request.documents) * 100
        )
        output = GENERATORS[kind](rows, request.settings, config)
        path = save_document(reporter, request, kind, output)
        outcome.documents.append(GeneratedDocument(kind, path, len(output)))

        # PI input: every later document is built from the Kepware tags.
        if (
            kind == DocumentKind.KEPWARE_TAGS
            and request.file_type == TagFileType.PI_TAGS
        ):
            rows = output.to_dict("records")


def save_document(
    reporter: Reporter, request: TagDocRequest, kind: DocumentKind, frame: pd.DataFrame
) -> Path:
    path = reporter.artifacts.path_for(
        f"{file_prefix(request)}-{kind.value}.csv",
        f"{kind.label} ({len(frame):,} rows)",
    )
    # Plain UTF-8 with no byte-order mark: Kepware and PI Builder import these
    # files, and a BOM would end up glued to the first header name.
    frame.to_csv(path, index=False, encoding="utf-8")
    reporter.debug.debug("Wrote %s rows to %s", len(frame), path)
    return path


def file_prefix(request: TagDocRequest) -> str:
    return safe_filename(request.settings.kepware_device or "device")
