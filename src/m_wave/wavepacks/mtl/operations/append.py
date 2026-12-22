# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
Append (update + insert) PI Builder records into a COPY of the MTL.

Design rules (agreed during the 1.0.0 append investigation)
-----------------------------------------------------------
1. NO FILTERS. The whole MTL table and the whole CSV are used. A filter in
   the request is ignored and recorded as a warning.
2. NO SILENT DROPS. Every CSV row ends up in exactly one bucket:
       rejected | inserted | updated | unchanged
   and every MTL row is kept. If the numbers do not add up, nothing is written.
3. THE MTL IS THE SCHEMA. PI Builder columns the mtl table does not use are left
   out and listed in the journal and dropped_csv_columns.csv. MTL columns missing
   from the CSV, missing key columns, duplicate keys or a missing Version column
   stop the run before anything is written.
4. EVERY MTL COLUMN IS COMPARED. The CSV must supply every MTL column except Version
   and columns represented in table.worksheet.mtl_only_columns in the configuration.
   A blank CSV cell DOES CLEAR the MTL value; every cleared value is listed in
   cleared_values.csv for review.
5. VERSION. Inserted and changed records get (MTL revision + 1). Unchanged
   records keep their Version.
6. FULL SORT. The finished table is sorted with the normal MTL sort rules.
7. WRITE TO A COPY, THEN PROVE IT. The MTL file is copied into the report
   folder as ..._INCOMPLETE.xlsx, the table in the copy is replaced and saved,
   then the copy is re-opened and read back. Only if the read-back equals the
   plan is it renamed ..._appended.xlsx. Otherwise it is renamed
   ..._UNVERIFIED_DO_NOT_USE.xlsx.

``plan_append`` has no Excel in it, so it is covered by plain pandas tests.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd

from m_wave.core.reporting.issues import ReportIssue, RunStopped, Severity
from m_wave.core.reporting.reporter import Reporter
from m_wave.wavepacks.mtl.config import TableContext
from m_wave.wavepacks.mtl.operations.excel import ExcelError, ExcelSession
from m_wave.wavepacks.mtl.operations.formatting import (
    VERSION_COLUMN,
    format_table,
    normalize_key_columns,
    remove_excel_text_prefix,
)
from m_wave.wavepacks.mtl.operations.sorting import sort_table

BLANK_KEY_LABEL = "(blank)"


# ----------------------------------------------------------------------
# Results
# ----------------------------------------------------------------------
@dataclass
class AppendPlan:
    """The finished table, planned in memory. Excel has not been touched."""

    table: pd.DataFrame
    inserted_keys: list[str] = field(default_factory=list)
    updated_keys: list[str] = field(default_factory=list)
    unchanged_keys: list[str] = field(default_factory=list)
    cleared_values: list[dict[str, Any]] = field(default_factory=list)
    blank_key_mtl_rows: int = 0


@dataclass
class AppendOutcome:
    """Everything the PDF needs. Created fresh for every run."""

    key_columns: list[str] = field(default_factory=list)
    source_revision: str = ""
    new_version: str = ""
    rows_in_mtl_before: int = 0
    rows_in_csv: int = 0
    rows_rejected: int = 0
    rows_in_mtl_after: int = 0
    blank_key_mtl_rows: int = 0
    dropped_csv_columns: list[str] = field(default_factory=list)
    ignored_csv_columns: list[str] = field(default_factory=list)
    inserted_keys: list[str] = field(default_factory=list)
    updated_keys: list[str] = field(default_factory=list)
    unchanged_keys: list[str] = field(default_factory=list)
    cleared_value_count: int = 0
    filter_action: str | None = None
    written: bool = False
    verified: bool = False
    output_path: Path | None = None
    issues: list[ReportIssue] = field(default_factory=list)

    def add_issue(self, check: str, detail: str, severity: Severity) -> None:
        self.issues.append(ReportIssue(check, detail, severity))


# ----------------------------------------------------------------------
# Canonical values: one spelling per value, so Excel's own conversions are
# never counted as changes. 1 / 1.0 / "1" -> "1", TRUE -> "true", blank -> None.
# ----------------------------------------------------------------------
def canonical_value(value: Any) -> str | None:
    if value is None or pd.isna(value):
        return None
    text = str(value).strip()
    if text == "":
        return None
    if text.lower() in ("true", "false"):
        return text.lower()
    try:
        number = float(text)
    except ValueError:
        return text
    return str(int(number)) if number.is_integer() else repr(number)


def same_value(a: Any, b: Any) -> bool:
    return canonical_value(a) == canonical_value(b)


def _verification_value(value: Any) -> str | None:
    """Normalize Excel carriage-return escapes and line endings for comparison."""
    if value is None or pd.isna(value):
        return None
    text = str(value).replace("_x000D_", "\r")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return canonical_value(text)


def _excel_value(value: Any) -> Any:
    """<NA> / NaN become None, so xlwings writes an empty cell."""
    return None if pd.isna(value) else value


def _key_tuple(row: pd.Series) -> tuple[str, ...]:
    """Blank parts become "" so blank parts of compound keys match each other."""
    return tuple("" if pd.isna(value) else str(value) for value in row)


def _key_label(key: tuple[str, ...]) -> str:
    return " | ".join(part if part else BLANK_KEY_LABEL for part in key)


def _keys_only(frame: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    return normalize_key_columns(frame[keys].copy(), keys)


def _has_key(key_frame: pd.DataFrame, keys: list[str]) -> pd.Series:
    """One key: it is filled. Several keys: at least one is filled."""
    if len(keys) == 1:
        return key_frame[keys[0]].notna()
    return key_frame.notna().any(axis=1)


# ----------------------------------------------------------------------
# Planning (pure pandas)
# ----------------------------------------------------------------------
def plan_append(
    mtl: pd.DataFrame,
    csv: pd.DataFrame,
    new_version: str,
    table: TableContext,
    reporter: Reporter,
) -> AppendPlan:
    """
    Build the final table in memory. Untouched cells keep their raw MTL value.
    Change detection uses the normal formatting rules, so "1" vs 1.0 or
    "TRUE" vs True are not counted as changes.
    """
    keys = list(table.rules.index_keys)
    columns = list(mtl.columns)
    data_columns = [c for c in csv.columns if c not in keys]

    mtl_compare = _formatted_for_comparing(mtl, table, reporter, "MTL")
    csv_compare = _formatted_for_comparing(csv, table, reporter, "PI Builder")

    mtl_keys = _keys_only(mtl, keys)
    csv_keys = _keys_only(csv, keys)
    mtl_has_key = _has_key(mtl_keys, keys)
    mtl_row_for_key = {
        _key_tuple(mtl_keys.loc[index]): index for index in mtl_keys.index[mtl_has_key]
    }

    planned = mtl.copy().astype(object)
    plan = AppendPlan(table=planned, blank_key_mtl_rows=int((~mtl_has_key).sum()))
    new_rows: list[dict[str, Any]] = []

    for csv_row in csv.index:
        key = _key_tuple(csv_keys.loc[csv_row])
        label = _key_label(key)
        mtl_row = mtl_row_for_key.get(key)

        if mtl_row is None:  # INSERT
            row: dict[str, Any] = {column: None for column in columns}
            for column in csv.columns:
                if column in table.worksheet.mtl_only_columns:
                    continue
                row[column] = _excel_value(csv.at[csv_row, column])
            row[VERSION_COLUMN] = new_version
            new_rows.append(row)
            plan.inserted_keys.append(label)
            continue

        changed = [
            column
            for column in data_columns
            if not same_value(
                mtl_compare.at[mtl_row, column], csv_compare.at[csv_row, column]
            )
        ]
        if not changed:  # UNCHANGED: the row stays exactly as it was
            plan.unchanged_keys.append(label)
            continue

        for column in changed:  # UPDATE only the changed cells
            if canonical_value(csv_compare.at[csv_row, column]) is None:
                plan.cleared_values.append(
                    {
                        "record_key": label,
                        "column": column,
                        "mtl_value": mtl.at[mtl_row, column],
                    }
                )
            planned.at[mtl_row, column] = _excel_value(csv.at[csv_row, column])
        planned.at[mtl_row, VERSION_COLUMN] = new_version
        plan.updated_keys.append(label)

    if new_rows:
        planned = pd.concat(
            [planned, pd.DataFrame(new_rows, columns=columns)], ignore_index=True
        )

    # Sort the keyed rows; MTL rows with blank keys are kept, at the end.
    keyed = _has_key(_keys_only(planned, keys), keys)
    sorted_keyed = sort_table(planned.loc[keyed], table)
    plan.table = pd.concat([sorted_keyed, planned.loc[~keyed]], ignore_index=True)[
        columns
    ]
    return plan


def _formatted_for_comparing(
    frame: pd.DataFrame, table: TableContext, reporter: Reporter, label: str
) -> pd.DataFrame:
    """A formatted copy used only to detect changes. Row positions must not move."""
    expected_rows = len(frame)
    formatted = format_table(frame.reset_index(drop=True), table, reporter, label)
    if label == "MTL":
        # format_table drops MTL rows with blank keys; put them back as empty
        # rows so positions still line up with the raw table.
        return formatted.reindex(range(expected_rows))
    formatted = remove_excel_text_prefix(formatted, table)
    if len(formatted) != expected_rows:
        raise RunStopped(
            "Planning the append",
            f"Formatting the {label} data changed its row count "
            f"({expected_rows:,} -> {len(formatted):,}). Nothing was written.",
            Severity.CRITICAL,
        )
    return formatted.reset_index(drop=True)


# ----------------------------------------------------------------------
# One append run
# ----------------------------------------------------------------------
class AppendRun:
    """
    Create one per run:

        outcome = AppendRun(table, document_number, reporter).run(mtl_path, csv_path, ...)

    ``read_mtl_table`` and ``read_csv`` are passed in so tests can supply
    DataFrames without Excel.
    """

    def __init__(
        self,
        table: TableContext,
        document_number: str,
        reporter: Reporter,
        read_mtl_table: Callable[[Path, TableContext], pd.DataFrame],
        read_csv: Callable[[Path, TableContext, Reporter], pd.DataFrame],
    ) -> None:
        self.table = table
        self.document_number = document_number
        self.reporter = reporter
        self.journal = reporter.journal
        self.notifier = reporter.notifier
        self.read_mtl_table = read_mtl_table
        self.read_csv = read_csv
        self.outcome = AppendOutcome(key_columns=list(table.rules.index_keys))

    def run(
        self, mtl_path: Path, csv_path: Path, source_revision: str
    ) -> AppendOutcome:
        """Raises RunStopped when the append cannot go ahead; nothing is written then."""
        outcome = self.outcome
        keys = outcome.key_columns
        outcome.source_revision = source_revision
        new_version = self._next_version(source_revision)

        self.journal.heading("Step 1: Read the full MTL table and PI Builder CSV")
        self.notifier.progress("Reading data tables...", 10.0)
        mtl = self.read_mtl_table(mtl_path, self.table).reset_index(drop=True)
        csv = self.read_csv(csv_path, self.table, self.reporter).reset_index(drop=True)
        outcome.rows_in_mtl_before = len(mtl)
        outcome.rows_in_csv = len(csv)
        self.journal.info(f"MTL rows: {len(mtl):,}   PI Builder rows: {len(csv):,}")
        self.notifier.progress("Saving 'as read' artifacts...", 20.0)
        self.reporter.artifacts.save_csv(
            "mtl_before_append.csv", mtl, "The MTL table as read"
        )
        self.reporter.artifacts.save_csv(
            "pi_builder_input.csv", csv, "The PI Builder CSV as read"
        )

        self.journal.heading("Step 2: Check columns, keys and duplicates")
        self.notifier.progress("Checking columns...", 30.0)
        csv = self._check_columns(mtl, csv, keys, self.table, outcome)
        self.notifier.progress("Rejecting rows without keys...", 40.0)
        csv = self._reject_rows_without_keys(csv, keys)
        self.notifier.progress("Removing excel artifacts...", 50.0)
        csv = remove_excel_text_prefix(csv, self.table)
        self.notifier.progress("Checking for duplicate keys...", 60.0)
        self._check_duplicate_keys(mtl, csv, keys)

        self.journal.heading("Step 3: Plan the update and insert")
        self.notifier.progress("Planning the update...", 70.0)
        plan = plan_append(mtl, csv, new_version, self.table, self.reporter)
        self.notifier.progress("Recording the plan...", 80.0)
        self._record_plan(plan)
        self._check_every_row_is_accounted_for(mtl, plan, keys)

        if not plan.inserted_keys and not plan.updated_keys:
            self.journal.info("Every PI Builder record already matches the MTL.")
            self.journal.info("Nothing to write. The MTL was not changed.")
            return outcome

        self.journal.heading("Step 4: Write to a copy of the MTL and verify it")
        self.notifier.progress("Verifying...", 95.0)
        self._write_and_verify(mtl_path, plan.table)
        return outcome

    # ------------------------------------------------------------------
    # Checks
    # ------------------------------------------------------------------
    def _next_version(self, revision: str) -> str:
        """
        Revisions are whole numbers displayed as decimals to a single thenths place
        (22.0, 23.0, 24.0). Anything else stops the run (3.10 must not become 4.1).
        """
        try:
            current = int(revision.strip())
        except ValueError:
            raise RunStopped(
                "MTL revision",
                f'The MTL revision "{revision}" is not a whole number, so new '
                "records cannot be versioned.",
            ) from None
        decimal_string = f"{(current + 1):.1f}"
        self.outcome.new_version = decimal_string
        self.journal.info(
            f"MTL revision: {current}. Changed records get Version {decimal_string}."
        )
        return decimal_string

    @staticmethod
    def _similar_column_names(missing: list[Any], extra: list[Any]) -> dict[str, str]:
        """
        Missing MTL columns that only differ from a CSV column by case or spaces.
        """

        def simplified(name: Any) -> str:
            return " ".join(str(name).split()).casefold()

        extra_by_simplified = {simplified(column): str(column) for column in extra}
        return {
            str(column): extra_by_simplified[simplified(column)]
            for column in missing
            if simplified(column) in extra_by_simplified
        }

    def _check_columns(
        self,
        mtl: pd.DataFrame,
        csv: pd.DataFrame,
        keys: list[str],
        table: TableContext,
        outcome: AppendOutcome,
    ) -> pd.DataFrame:
        """
        The MTL table is the schema, pi builder columns not in the mtl are dropped,
        mtl columns except version and 'mtl_only_columns' must be in the csv
        (missing columns stop the run), the version is always set by m-wave
        """
        if VERSION_COLUMN not in mtl.columns:
            raise RunStopped(
                "Checking columns", f'The MTL table has no "{VERSION_COLUMN}" column.'
            )
        for label, frame in (("MTL table", mtl), ("PI Builder CSV", csv)):
            missing = [key for key in keys if key not in frame.columns]
            if missing:
                raise RunStopped(
                    "Checking columns",
                    f"The {label} is missing key column(s): {', '.join(missing)}. "
                    "Check that the correct file and worksheet were selected.",
                )
        if VERSION_COLUMN in csv.columns:
            self.journal.info(
                f'The PI Builder "{VERSION_COLUMN}" column shall be ignored; '
                "M-WAVE sets it instead."
            )
            csv = csv.drop(columns=[VERSION_COLUMN])

        # Remove extra PI Builder columns
        mtl_columns = set(mtl.columns)
        extra_columns = [col for col in csv.columns if col not in mtl_columns]
        mtl_only_csv_columns = [
            col for col in csv.columns if col in table.worksheet.mtl_only_columns
        ]

        if mtl_only_csv_columns:
            csv.drop(columns=mtl_only_csv_columns)
            outcome.ignored_csv_columns = mtl_only_csv_columns
            self.reporter.artifacts.save_csv(
                "ignored_csv_columns.csv",
                [(name,) for name in mtl_only_csv_columns],
                "MTL/CMD columns that shall only be updated manually, "
                "caught in the PI Builder CSV. (ignored)",
                headers="column",
            )
            self.journal.info(
                f"MTL-only csv columns were ignored: {', '.join(mtl_only_csv_columns)}"
            )

        if extra_columns:
            csv = csv.drop(columns=extra_columns)
            extra_names = [str(col) for col in extra_columns]
            self.outcome.dropped_csv_columns = extra_names
            self.reporter.artifacts.save_csv(
                "dropped_csv_columns.csv",
                [(name,) for name in extra_names],
                "PI Builder columns the MTL table does not use (left out)",
                headers=["column"],
            )
            self.journal.info(
                f"The PI Builder CSV has {len(extra_names)} column(s) this MTL table "
                f"does not use. They were left out of the append operation: "
                f"{', '.join(extra_names)}"
            )

        required = [col for col in mtl.columns if col != VERSION_COLUMN]
        required = [
            col for col in required if col not in table.worksheet.mtl_only_columns
        ]
        missing = [col for col in required if col not in csv.columns]

        if missing:
            missing_names = [str(col) for col in missing]
            detail = (
                f"The PI Builder CSV is missing {len(missing_names)} column(s) the "
                f"MTL table needs: {', '.join(missing_names)}. The append operation "
                f"cannot run without them. Export these columns from PI Builder and "
                f"try again. Nothing was written."
            )
            for wanted, found in self._similar_column_names(
                missing, extra_columns
            ).items():
                detail += (
                    f" The CSV has '{found}', which may be '{wanted}' with different "
                    "spelling, spacing or case."
                )
            self.journal.error(detail)
            raise RunStopped("Checking columns", detail)

        self.journal.info("✅ The CSV columns match the MTL table.")
        return csv

    def _reject_rows_without_keys(
        self, csv: pd.DataFrame, keys: list[str]
    ) -> pd.DataFrame:
        """
        A row that can never be matched is rejected: one key and it is blank,
        or several keys and ALL are blank. Some blank parts are fine (parents).
        """
        key_frame = _keys_only(csv, keys)
        no_key = ~_has_key(key_frame, keys)
        count = int(no_key.sum())
        if not count:
            self.journal.info("✅ Every PI Builder row has a usable key.")
            return csv

        self.outcome.rows_rejected = count
        rejected = csv.loc[no_key].copy()
        rejected.insert(0, "csv_row_number", rejected.index + 2)  # header + 1-based
        rejected.insert(1, "rejection_reason", "Key column(s) blank")
        self.reporter.artifacts.save_csv(
            "rejected_rows.csv", rejected, "PI Builder rows with blank keys"
        )
        message = (
            f"{count:,} PI Builder row(s) have blank keys and cannot be matched. "
            "They are listed in rejected_rows.csv."
        )
        self.journal.warning(message)
        self.outcome.add_issue("Rows with blank keys", message, Severity.WARNING)

        keep_going = self.notifier.ask(
            f"{message}\n\nContinue the append WITHOUT these rows?",
            title="Rows rejected",
            yes_text="Continue without them",
            no_text="Stop",
            default=False,
        )
        if not keep_going:
            raise RunStopped(
                "Rows with blank keys", "Stopped by the user. Nothing was written."
            )
        return csv.loc[~no_key].reset_index(drop=True)

    def _check_duplicate_keys(
        self, mtl: pd.DataFrame, csv: pd.DataFrame, keys: list[str]
    ) -> None:
        for label, frame, filename in (
            ("PI Builder CSV", csv, "duplicate_keys_input.csv"),
            ("MTL table", mtl, "duplicate_keys_mtl.csv"),
        ):
            key_frame = _keys_only(frame, keys)
            if label == "MTL table":  # MTL rows with blank keys are kept, not matched
                key_frame = key_frame.loc[_has_key(key_frame, keys)]
            duplicated = key_frame.duplicated(keep=False)
            if duplicated.any():
                self.reporter.artifacts.save_csv(
                    filename,
                    frame.loc[duplicated.index[duplicated]],
                    f"Duplicate keys in the {label}",
                )
                raise RunStopped(
                    "Duplicate keys",
                    f"The {label} has {int(duplicated.sum()):,} row(s) sharing a key "
                    f"({', '.join(keys)}). Every key must be unique. See {filename}.",
                )
        self.journal.info("✅ No duplicate keys in either file.")

    def _record_plan(self, plan: AppendPlan) -> None:
        outcome = self.outcome
        outcome.inserted_keys = plan.inserted_keys
        outcome.updated_keys = plan.updated_keys
        outcome.unchanged_keys = plan.unchanged_keys
        outcome.cleared_value_count = len(plan.cleared_values)
        outcome.blank_key_mtl_rows = plan.blank_key_mtl_rows
        outcome.rows_in_mtl_after = len(plan.table)

        self.journal.info(f"Records inserted:  {len(plan.inserted_keys):,}")
        self.journal.info(f"Records updated:   {len(plan.updated_keys):,}")
        self.journal.info(f"Records unchanged: {len(plan.unchanged_keys):,}")
        artifacts = self.reporter.artifacts
        artifacts.save_csv(
            "row_accounting.csv",
            [(key, "Inserted") for key in plan.inserted_keys]
            + [(key, "Updated") for key in plan.updated_keys]
            + [(key, "Unchanged") for key in plan.unchanged_keys],
            "What happened to every PI Builder record",
            headers=["record_key", "action"],
        )
        if plan.cleared_values:
            artifacts.save_csv(
                "cleared_values.csv",
                pd.DataFrame(plan.cleared_values),
                "MTL values cleared because the PI Builder cell was blank",
            )
            message = (
                f"{len(plan.cleared_values):,} MTL value(s) will be cleared because the "
                "PI Builder cell was blank. Review cleared_values.csv."
            )
            self.journal.warning(message)
            outcome.add_issue("Values cleared by blank input", message, Severity.REVIEW)
        if plan.blank_key_mtl_rows:
            message = (
                f"{plan.blank_key_mtl_rows:,} existing MTL row(s) have blank keys. They "
                "were kept unchanged, at the end of the table."
            )
            self.journal.warning(message)
            outcome.add_issue("MTL rows with blank keys", message, Severity.WARNING)
        artifacts.save_csv(
            "mtl_after_append_planned.csv",
            plan.table,
            "The complete MTL table M-WAVE will write",
        )

    def _check_every_row_is_accounted_for(
        self, mtl: pd.DataFrame, plan: AppendPlan, keys: list[str]
    ) -> None:
        """Arithmetic that must hold before anything is written."""
        outcome = self.outcome
        problems: list[str] = []
        if len(plan.table) != len(mtl) + len(plan.inserted_keys):
            problems.append(
                f"Row count: {len(plan.table):,} planned, but {len(mtl):,} + "
                f"{len(plan.inserted_keys):,} inserted were expected."
            )
        handled = (
            len(plan.inserted_keys) + len(plan.updated_keys) + len(plan.unchanged_keys)
        )
        if handled + outcome.rows_rejected != outcome.rows_in_csv:
            problems.append(
                f"Input accounting: {handled:,} handled + {outcome.rows_rejected:,} rejected "
                f"is not {outcome.rows_in_csv:,} input rows."
            )
        keys_before = {_key_tuple(row) for _, row in _keys_only(mtl, keys).iterrows()}
        keys_after = {
            _key_tuple(row) for _, row in _keys_only(plan.table, keys).iterrows()
        }
        if not keys_before <= keys_after:
            problems.append(
                f"{len(keys_before - keys_after):,} MTL record(s) would be lost."
            )

        if problems:
            for problem in problems:
                outcome.add_issue("Pre-write check", problem, Severity.CRITICAL)
            raise RunStopped(
                "Pre-write checks",
                "Safety checks failed: " + " ".join(problems),
                Severity.CRITICAL,
            )
        self.journal.info("✅ Pre-write checks passed: every row is accounted for.")

    # ------------------------------------------------------------------
    # Excel
    # ------------------------------------------------------------------
    def _write_and_verify(self, mtl_path: Path, planned: pd.DataFrame) -> None:
        base_name = f"{self.document_number}_v{self.outcome.new_version}"
        artifacts = self.reporter.artifacts
        working_copy = artifacts.copy_in(
            mtl_path,
            f"{base_name}_INCOMPLETE.xlsx",
            "Working copy of the MTL (not finished)",
        )
        self.outcome.output_path = working_copy
        try:
            self._write_table(working_copy, planned)
            self.outcome.written = True
            self._verify_readback(working_copy, planned)
        finally:
            if self.outcome.verified:
                final_name = f"{base_name}_appended.xlsx"
                description = "The appended MTL, verified by reading it back"
            else:
                final_name = f"{base_name}_UNVERIFIED_DO_NOT_USE.xlsx"
                description = "UNVERIFIED copy of the MTL. Do not use."
            try:
                self.outcome.output_path = artifacts.rename(
                    working_copy, final_name, description
                )
            except OSError as error:
                self.reporter.debug.error(
                    "Could not rename the working copy", error=error
                )

    def _write_table(self, workbook_path: Path, planned: pd.DataFrame) -> None:
        values = planned.astype(object).where(planned.notna(), None)
        worksheet = self.table.worksheet
        try:
            with ExcelSession() as excel:
                workbook = excel.open_workbook(workbook_path)
                excel_table = excel.find_table(
                    workbook, worksheet.name, worksheet.table_id
                )
                self._clear_filters_or_stop(excel, excel_table)
                excel_table.update(values, index=False)  # resizes the table to fit
                self.journal.info("Table values written to the working copy.")
                excel.save(workbook)
                self.journal.info("Working copy saved.")
        except ExcelError as error:
            raise RunStopped(
                "Writing the working copy", str(error), Severity.CRITICAL
            ) from error

    def _clear_filters_or_stop(self, excel: ExcelSession, excel_table: Any) -> None:
        outcome = self.outcome
        if not excel.table_is_filtered(excel_table):
            outcome.filter_action = "No active filter was found on the table."
            self.journal.info("✅ No active filters on the table.")
            return

        clear_it = self.notifier.ask(
            f"The table on '{self.table.worksheet.name}' has an active filter (hidden "
            "rows).\n\nM-WAVE can show all rows in its working copy before writing. "
            "Your original MTL file is not changed either way.\n\n"
            "Clear the filter in the working copy?",
            title="Active filter found",
            yes_text="Clear it for me",
            no_text="Stop",
            default=False,
        )
        if not clear_it:
            outcome.filter_action = (
                "An active filter was found. The user stopped the run."
            )
            raise RunStopped(
                "Table filter", "Stopped: the MTL table had an active filter."
            )

        excel.clear_filters(excel_table)
        if excel.table_is_filtered(excel_table):
            outcome.filter_action = "The filter could not be cleared automatically."
            raise RunStopped("Table filter", outcome.filter_action)
        outcome.filter_action = "An active filter was cleared in the working copy."
        self.journal.info(outcome.filter_action)
        outcome.add_issue("Table filter", outcome.filter_action, Severity.REVIEW)

    def _verify_readback(self, workbook_path: Path, planned: pd.DataFrame) -> None:
        """Re-open the saved copy and prove it holds exactly the planned table."""
        self.journal.info("Re-opening the saved copy to verify it...")
        readback = self.read_mtl_table(workbook_path, self.table)

        problem: str | None = None
        if len(readback) != len(planned):
            problem = f"The saved file has {len(readback):,} rows; {len(planned):,} were planned."
        elif list(readback.columns) != list(planned.columns):
            problem = "The saved table's columns differ from the plan."
        else:
            # Compare values in written order, normalizing Excel's equivalent
            # carriage-return escapes and line endings on both sides.
            want = planned.reset_index(drop=True).apply(
                lambda col: col.map(_verification_value)
            )
            got = readback.reset_index(drop=True).apply(
                lambda col: col.map(_verification_value)
            )
            differing_rows = (
                want.fillna("<blank>").values != got.fillna("<blank>").values
            ).any(axis=1)
            if differing_rows.any():
                self.reporter.artifacts.save_csv(
                    "verification_differences.csv",
                    readback.loc[differing_rows],
                    "Rows in the saved file that differ from the plan",
                )
                problem = f"{int(differing_rows.sum()):,} row(s) differ from the plan."

        if problem is not None:
            self.journal.error_banner(
                "VERIFICATION FAILED - DO NOT USE THE OUTPUT FILE"
            )
            self.journal.error(problem)
            self.outcome.add_issue("Read-back verification", problem, Severity.CRITICAL)
            return
        self.outcome.verified = True
        self.journal.subtitle("VERIFIED: THE SAVED COPY MATCHES THE PLAN EXACTLY")
