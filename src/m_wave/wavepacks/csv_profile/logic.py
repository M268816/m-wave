"""
The CSV Profile WavePack's logic. No tkinter: it runs on the worker thread
and talks to the screen only through ``reporter``.

This is the smallest complete example of every reporting tool:

    reporter.journal    steps a reviewer can follow (journal.log + the screen)
    reporter.notifier   progress text, and one yes/no question
    reporter.artifacts  a CSV a reviewer can open
    reporter.debug      detail only a developer needs
    return value        the PDF template (the summary page)
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from m_wave.core.reporting.issues import ReportIssue, RunStopped, Severity
from m_wave.core.reporting.reporter import Reporter
from m_wave.core.reporting.status import RunStatus
from m_wave.wavepacks.csv_profile.models import ProfileRequest
from m_wave.wavepacks.csv_profile.report import ColumnProfile, ProfileReport

LARGE_FILE_ROWS = 100_000  # above this, ask before profiling


@dataclass
class _Counts:
    rows: int
    duplicate_keys: int
    blank_keys: int


def run_profile(reporter: Reporter, request: ProfileRequest) -> ProfileReport:
    journal = reporter.journal
    journal.title("CSV PROFILE")
    journal.info(f"File: {request.csv_path}")

    report = ProfileReport(csv_path=request.csv_path)
    try:
        frame = read_csv(reporter, request)
        key_column = choose_key_column(frame, request)
        report.key_column = key_column
        report.row_count = len(frame)
        report.columns = profile_columns(reporter, frame)
        report.duplicate_keys, report.blank_keys = check_key_column(
            reporter, frame, key_column
        )
    except RunStopped as stop:
        journal.error(stop.issue.detail)
        report.issues.append(stop.issue)
        report.status = RunStatus.FAIL
        return report

    report.issues += findings(report)
    report.status = RunStatus.FAIL if report.issues else RunStatus.PASS
    journal.subtitle(f"RESULT: {report.status.label}")
    return report


# ----------------------------------------------------------------------
# Steps (each one is a plain function, easy to test on its own)
# ----------------------------------------------------------------------
def read_csv(reporter: Reporter, request: ProfileRequest) -> pd.DataFrame:
    reporter.journal.heading("Step 1: Read the file")
    reporter.notifier.progress("Reading the CSV...", 10)
    if not request.csv_path.is_file():
        raise RunStopped(
            "Reading the file", f"The file was not found: {request.csv_path}"
        )
    try:
        frame = pd.read_csv(request.csv_path, dtype=str, keep_default_na=False)
    except (
        UnicodeDecodeError,
        pd.errors.ParserError,
        pd.errors.EmptyDataError,
    ) as error:
        raise RunStopped(
            "Reading the file", f"The file could not be read as CSV: {error}"
        ) from error
    reporter.journal.info(
        f"Read {len(frame):,} rows and {len(frame.columns):,} columns."
    )
    reporter.debug.info("Columns: %s", list(frame.columns))

    # The one question this pack asks. Notifier.ask blocks this WORKER thread
    # until the user answers on the UI thread; the screen stays responsive.
    if len(frame) > LARGE_FILE_ROWS and not reporter.notifier.ask(
        f"This file has {len(frame):,} rows. Profiling may take a while. Continue?",
        title="Large file",
        yes_text="Continue",
        no_text="Stop",
    ):
        raise RunStopped(
            "Large file", "Stopped by the user before profiling.", Severity.INFO
        )
    return frame


def choose_key_column(frame: pd.DataFrame, request: ProfileRequest) -> str:
    if frame.columns.empty:
        raise RunStopped("Choosing the key column", "The file has no columns.")
    wanted = request.key_column.strip()
    if not wanted:
        return str(frame.columns[0])
    if wanted not in frame.columns:
        raise RunStopped(
            "Choosing the key column",
            f'The column "{wanted}" is not in the file. Columns: {", ".join(frame.columns)}',
        )
    return wanted


def profile_columns(reporter: Reporter, frame: pd.DataFrame) -> list[ColumnProfile]:
    reporter.journal.heading("Step 2: Profile every column")
    profiles = []
    for number, column in enumerate(frame.columns, start=1):
        reporter.notifier.progress(
            f"Profiling {column}", 10 + 80 * number / len(frame.columns)
        )
        values = frame[column].str.strip()
        profiles.append(
            ColumnProfile(
                name=str(column),
                blank_count=int((values == "").sum()),
                distinct_count=int(values[values != ""].nunique()),
                longest_value=int(values.str.len().max() or 0),
            )
        )
    reporter.artifacts.save_csv(
        "column_profile.csv",
        pd.DataFrame([vars(profile) for profile in profiles]),
        "Blank, distinct and longest-value counts for every column",
    )
    for profile in profiles:
        reporter.journal.info(
            f"{profile.name}: {profile.blank_count:,} blank, {profile.distinct_count:,} distinct"
        )
    return profiles


def check_key_column(
    reporter: Reporter, frame: pd.DataFrame, key_column: str
) -> tuple[int, int]:
    reporter.journal.heading(f"Step 3: Check that {key_column} is unique")
    keys = frame[key_column].str.strip()
    blank = keys == ""
    duplicated = keys[~blank].duplicated(keep=False)
    if duplicated.any():
        reporter.artifacts.save_csv(
            "duplicate_keys.csv",
            frame.loc[duplicated[duplicated].index],
            f"Rows whose {key_column} appears more than once",
        )
    duplicate_count = int(keys[~blank].duplicated().sum())
    reporter.journal.info(
        f"Duplicate keys: {duplicate_count:,}   Blank keys: {int(blank.sum()):,}"
    )
    return duplicate_count, int(blank.sum())


def findings(report: ProfileReport) -> list[ReportIssue]:
    issues = []
    if report.duplicate_keys:
        issues.append(
            ReportIssue(
                "Unique keys",
                f"{report.duplicate_keys:,} duplicate value(s) in {report.key_column}. "
                "See duplicate_keys.csv.",
            )
        )
    if report.blank_keys:
        issues.append(
            ReportIssue(
                "Blank keys",
                f"{report.blank_keys:,} row(s) have a blank {report.key_column}.",
            )
        )
    empty_columns = [
        c.name for c in report.columns if c.blank_count == report.row_count
    ]
    if empty_columns and report.row_count:
        issues.append(
            ReportIssue("Empty columns", ", ".join(empty_columns), Severity.WARNING)
        )
    return issues
