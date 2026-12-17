# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
MTL/CMD Append (update + insert) for the refactored M-WAVE.

Location: src/m_wave/extensions/mtl/function/append.py  (replaces the old file)

Design rules (agreed during the 1.0.0 append investigation)
------------------------------------------------------------
1. NO FILTERS. The whole MTL table and the whole PI Builder CSV are used.
   A filter in the request is ignored and recorded as a warning.
2. NO SILENT DROPS. Every PI Builder row ends up in exactly one bucket:
       rejected | inserted | updated | unchanged
   and every MTL row is preserved. The numbers must add up or nothing is written.
3. MTL IS THE SCHEMA. Unknown input columns, missing key columns, duplicate keys
   (in either file) or a missing Version column stop the run before writing.
4. COLUMN-SCOPED UPDATES. Only columns present in the CSV are written to a
   matched record. Columns absent from the CSV keep their MTL value.
   A BLANK cell in the CSV DOES clear the MTL value (PI Builder exported it as
   blank), but every cleared value is listed in cleared_values.csv for review.
5. VERSION. Version = current MTL version + 1, only on inserted and changed
   records. Unchanged matches keep their existing Version.
6. FULL SORT. The finished table is sorted with the normal MTL sort rules.
7. WRITE TO A COPY, THEN PROVE IT. The source MTL is copied into the report
   folder (file copy, Excel never saves over the original). The table in the
   copy is replaced, saved, closed, re-opened and read back. The run only
   PASSES if the read-back data equals the planned table exactly.

The pure planning step (_plan) has no Excel in it, so it can be checked with
plain pandas data.
"""

from __future__ import annotations

# stdlib
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# third party
import pandas as pd
import pywintypes
import xlwings as xl

# local core
from m_wave.core.reporting.artifacts import Artifact
from m_wave.core.reporting.pdf.utils import PDFReportStatus
from m_wave.core.reporting.reporter import Reporter

# local extension
from m_wave.wavepacks.mtl.format.formatting import Formatting
from m_wave.wavepacks.mtl.format.sorting import Sorting
from m_wave.wavepacks.mtl.operations.extract import DataExtractor
from m_wave.wavepacks.mtl.pdf_template import AppendPDFTemplate, ReportIssue
from m_wave.wavepacks.mtl.utils import ProcessorRequest
from m_wave.wavepacks.mtl.utils.metadata import Metadata

VERSION_COLUMN = "Version"
OLE_BUSY = -2146777998
SAVE_RETRIES = 3
SAVE_RETRY_DELAY = 3.0


class AppendStopped(Exception):
    """
    Raised inside the append when a validation check fails.
    Nothing has been written when this is raised; the run ends as FAIL.
    """


# -----------------------------------------------------------------------------
# Results
# -----------------------------------------------------------------------------
@dataclass
class AppendPlan:
    """The result of planning the upsert. Nothing has touched Excel yet."""

    table: pd.DataFrame  # final, sorted MTL table (raw values) to write
    inserted_keys: list[str] = field(default_factory=list)
    updated_keys: list[str] = field(default_factory=list)
    unchanged_keys: list[str] = field(default_factory=list)
    cleared_values: list[dict[str, Any]] = field(default_factory=list)
    blank_key_mtl_rows: int = 0


@dataclass
class AppendOutcome:
    """Everything the PDF needs. Reset at the start of every run."""

    rows_in_mtl_before: int = 0
    rows_in_pib: int = 0
    rows_rejected: int = 0
    rows_in_mtl_after: int = 0
    blank_key_mtl_rows: int = 0
    inserted_keys: list[str] = field(default_factory=list)
    updated_keys: list[str] = field(default_factory=list)
    unchanged_keys: list[str] = field(default_factory=list)
    cleared_value_count: int = 0
    key_columns: list[str] = field(default_factory=list)
    new_version: str = ""
    source_revision: str = ""
    filter_action: str | None = None
    written_to_mtl: bool = False
    verified: bool = False
    mtl_output_path: Path | None = None
    issues: list[ReportIssue] = field(default_factory=list)


# -----------------------------------------------------------------------------
# Appender
# -----------------------------------------------------------------------------
class DataAppender:
    def __init__(
        self,
        reporter: Reporter,
        metadata: Metadata,
        extractor: DataExtractor,
        formatter: Formatting,
        sorter: Sorting,
    ) -> None:
        self.reporter = reporter
        self.journal = reporter.journal
        self.notify = reporter.notifier
        self.debug = reporter.debug
        self.metadata = metadata
        self.extractor = extractor
        self.formatter = formatter
        self.sorter = sorter
        self.outcome = AppendOutcome()

    def _read_source_revision(self, request: ProcessorRequest) -> str:
        """
        The revision of the workbook being appended to. Read from the file itself.
        """
        try:
            revision = self.extractor.get_last_revision(request.mtl_file_path)
        except Exception as e:
            raise AppendStopped(
                f"The revision of the selected MTL could not be read: {e}"
            ) from e

        revision = str(revision or "").strip()
        if not revision:
            raise AppendStopped(
                "The selected MTL has no readable revision, so new records "
                "cannot be versioned."
            )

        self.outcome.source_revision = revision
        self.journal.info(f"Source MTL revision (read from file): {revision}")

        shown = (request.expected_revision or "").strip()
        if shown and shown != revision:
            raise AppendStopped(
                f"The revision shown in M-WAVE ({shown}) does not match the "
                f"selected workbook ({revision}). Re-select the file or re-import "
                "the MTL."
            )

        return revision

    # =========================================================================
    # Entry point (called by Processor.run_append on the worker thread)
    # =========================================================================
    def run(self, request: ProcessorRequest) -> AppendPDFTemplate:
        self.outcome = AppendOutcome()
        self.extractor.report_issues.clear()
        self.formatter.report_issues.clear()

        try:
            self.metadata.reload_config()
            self.metadata.set_worksheet_name(request.mtl_worksheet_name)
            self.journal.title(
                f"APPEND STARTED FOR WORKSHEET: {request.mtl_worksheet_name}"
            )
            self.journal.subtitle(
                f"THIS REPORT WAS GENERATED BY: {request.user} "
                f"ON {request.start_datetime}"
            )
            self._ignore_filter(request.filter)

            if not self.metadata.can_compare_worksheet():
                raise AppendStopped(
                    "This table does not yet have the capability to process data."
                )

            source_revision = self._read_source_revision(request)
            new_version = self._next_version(source_revision)
            keys = list(self.metadata.get_table_index_keys())
            self.outcome.key_columns = keys

            # 1. Extract (full tables, no filter) -------------------------
            self.journal.heading(
                "Step 1: Extract the full MTL table and PI Builder CSV"
            )
            mtl_raw = self.extractor.extract_mtl_table(request.mtl_file_path)
            pib_raw = self.extractor.extract_pib_csv(request.pib_file_path, "")
            if mtl_raw.empty or pib_raw.empty:
                raise AppendStopped(
                    "The MTL table or the PI Builder CSV could not be read, or is empty."
                )
            mtl_raw = mtl_raw.reset_index(drop=True)
            pib_raw = pib_raw.reset_index(drop=True)
            self.outcome.rows_in_mtl_before = len(mtl_raw)
            self.outcome.rows_in_pib = len(pib_raw)
            self.journal.info(f"MTL rows: {len(mtl_raw):,}")
            self.journal.info(f"PI Builder rows: {len(pib_raw):,}")
            self.reporter.artifacts.save_csv(
                "mtl_before_append.csv", mtl_raw, "The MTL table exactly as extracted"
            )
            self.reporter.artifacts.save_csv(
                "pi_builder_input.csv", pib_raw, "The PI Builder CSV exactly as read"
            )

            # 2. Validate ---------------------------------------------------
            self.journal.heading("Step 2: Validate columns, keys and duplicates")
            pib_raw = self._validate_schema(mtl_raw, pib_raw, keys)
            pib_raw = self._reject_invalid_rows(pib_raw, keys)
            pib_raw = self.formatter.normalize_pi_builder_config_strings(pib_raw)
            self._check_duplicates(mtl_raw, pib_raw, keys)

            # 3. Plan -------------------------------------------------------
            self.journal.heading("Step 3: Plan the update/insert")
            plan = self._plan(mtl_raw, pib_raw, keys, new_version)
            self._record_plan(plan)
            self._check_invariants(mtl_raw, plan, keys)

            if not plan.inserted_keys and not plan.updated_keys:
                self.journal.info("Every PI Builder record already matches the MTL.")
                self.journal.info("Nothing to write. The MTL was not changed.")
                return self._build_pdf(request, PDFReportStatus.PASS)

            # 4. Write to a copy and verify ---------------------------------
            self.journal.heading("Step 4: Write to a copy of the MTL and verify")
            output_path = self._write_copy(request.mtl_file_path, plan.table)
            if output_path is None:
                return self._build_pdf(request, PDFReportStatus.FAIL)
            self._verify_readback(output_path, plan.table)

            status = (
                PDFReportStatus.PASS if self.outcome.verified else PDFReportStatus.FAIL
            )
            self.journal.subtitle(f"APPEND RESULT: {status.label}")
            return self._build_pdf(request, status)

        except AppendStopped as stop:
            self.journal.error_banner("APPEND STOPPED - NOTHING WAS WRITTEN")
            self.journal.error(str(stop))
            self.notify.error(f"The append was stopped:\n\n{stop}", "Append stopped")
            self._issue("Append stopped", str(stop), "error")
            return self._build_pdf(request, PDFReportStatus.FAIL)

        except Exception as error:
            msg = "An unexpected error occurred during the append process."
            self.journal.error_banner(msg)
            self.journal.error(f"{error}")
            self.debug.error(msg + ": %s", error, error=error)
            self._issue("Unexpected append error", f"{msg} {error}", "critical")
            return self._build_pdf(request, PDFReportStatus.ERRORED)

    # =========================================================================
    # Step helpers
    # =========================================================================
    def _ignore_filter(self, filter_string: str | None) -> None:
        if filter_string:
            msg = (
                f'A filter ("{filter_string}") was entered. Append never filters: '
                "the full MTL table and the full PI Builder CSV are used."
            )
            self.journal.warning(msg)
            self._issue("Filter ignored", msg, "warning")
        else:
            self.journal.subtitle("APPEND USES THE FULL MTL AND FULL PI BUILDER FILE")

    def _next_version(self, current: str) -> int | float:
        """Current source revision + 1, as text without a trailing .0."""
        try:
            number = float(current) + 1
        except ValueError:
            raise AppendStopped(
                f'The current MTL version "{current}" is not a number.'
            ) from None
        value: int | float = int(number) if number.is_integer() else number
        self.outcome.new_version = str(value)
        self.journal.info(
            f"Current MTL version: {current}. Changed records get: {value}"
        )
        return value

    def _validate_schema(
        self, mtl: pd.DataFrame, pib: pd.DataFrame, keys: list[str]
    ) -> pd.DataFrame:
        if VERSION_COLUMN not in mtl.columns:
            raise AppendStopped(
                f'The MTL table has no "{VERSION_COLUMN}" column, so changed '
                "records cannot be versioned."
            )

        missing_keys = [k for k in keys if k not in mtl.columns]
        if missing_keys:
            raise AppendStopped(
                f"The MTL table is missing key column(s): {', '.join(missing_keys)}."
            )

        missing_keys = [k for k in keys if k not in pib.columns]
        if missing_keys:
            raise AppendStopped(
                "The PI Builder CSV is missing key column(s): "
                f"{', '.join(missing_keys)}. Check that the correct file was selected."
            )

        if VERSION_COLUMN in pib.columns:
            self.journal.info(
                f'The PI Builder "{VERSION_COLUMN}" column is ignored. Version is '
                "set by M-WAVE."
            )
            pib = pib.drop(columns=[VERSION_COLUMN])

        unknown = sorted(set(pib.columns) - set(mtl.columns))
        if unknown:
            raise AppendStopped(
                "The PI Builder CSV has column(s) that do not exist in the MTL "
                f"table: {', '.join(map(str, unknown))}. Check that the correct "
                "file and worksheet were selected."
            )

        absent = [
            c for c in mtl.columns if c not in pib.columns and c != VERSION_COLUMN
        ]
        if absent:
            msg = (
                f"{len(absent)} MTL column(s) are not in the PI Builder CSV and "
                f"will keep their MTL values: {', '.join(map(str, absent))}"
            )
            self.journal.warning(msg)
            self._issue("Columns not in input", msg, "warning")
        else:
            self.journal.info("✅ Input columns match the MTL table.")
        return pib

    def _normalized_keys(self, df: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
        """Key columns only, whitespace-normalized, blanks as <NA>."""
        return self.formatter._normalize_key_columns(df[keys].copy(), keys)

    def _reject_invalid_rows(self, pib: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
        """
        Reject rows that cannot be matched to anything:
            single key  -> the key is blank
            compound key -> every key part is blank
        Compound keys with SOME blank parts are valid (parent records) and kept.
        """
        key_frame = self._normalized_keys(pib, keys)
        if len(keys) == 1:
            invalid = key_frame[keys[0]].isna()
        else:
            invalid = key_frame.isna().all(axis=1)

        count = int(invalid.sum())
        if not count:
            self.journal.info("✅ Every PI Builder row has a usable key.")
            return pib

        self.outcome.rows_rejected = count
        rejected = pib.loc[invalid].copy()
        rejected.insert(0, "csv_row_number", rejected.index + 2)  # +header, 1-based
        rejected.insert(1, "rejection_reason", "Key column(s) blank")
        self.reporter.artifacts.save_csv(
            "rejected_rows.csv", rejected, "PI Builder rows rejected (blank keys)"
        )
        msg = (
            f"{count:,} PI Builder row(s) have blank key values and cannot be "
            "matched. They are listed in rejected_rows.csv."
        )
        self.journal.warning(msg)
        self._issue("Rows with blank keys", msg, "warning")

        go_on = self.notify.ask(
            f"{msg}\n\nContinue the append WITHOUT these rows?",
            title="Rows rejected",
            yes_text="Continue without them",
            no_text="Stop",
            default=False,
        )
        if not go_on:
            raise AppendStopped(
                "Stopped by the user because some PI Builder rows had blank keys."
            )
        return pib.loc[~invalid].reset_index(drop=True)

    def _check_duplicates(
        self, mtl: pd.DataFrame, pib: pd.DataFrame, keys: list[str]
    ) -> None:
        for label, df, filename in (
            ("PI Builder CSV", pib, "duplicate_keys_input.csv"),
            ("MTL table", mtl, "duplicate_keys_mtl.csv"),
        ):
            key_frame = self._normalized_keys(df, keys)
            if label == "MTL table":  # blank-key MTL rows are preserved, not matched
                key_frame = key_frame.loc[self._has_key(key_frame, keys)]
            dupes = key_frame.duplicated(keep=False)
            if dupes.any():
                self.reporter.artifacts.save_csv(
                    filename,
                    df.loc[dupes.index[dupes]],
                    f"Duplicate keys in the {label}",
                )
                raise AppendStopped(
                    f"The {label} has {int(dupes.sum()):,} row(s) sharing a key "
                    f"({', '.join(keys)}). Each key must be unique. See {filename}."
                )
        self.journal.info("✅ No duplicate keys in either file.")

    @staticmethod
    def _has_key(key_frame: pd.DataFrame, keys: list[str]) -> pd.Series:
        if len(keys) == 1:
            return key_frame[keys[0]].notna()
        return key_frame.notna().any(axis=1)

    @staticmethod
    def _key_tuple(row: pd.Series) -> tuple:
        """<NA> becomes "" so blank parts of compound keys match each other."""
        return tuple("" if pd.isna(v) else str(v) for v in row)

    @staticmethod
    def _key_label(key: tuple) -> str:
        return " | ".join(part if part else "(blank)" for part in key)

    # -------------------------------------------------------------------------
    def _plan(
        self,
        mtl: pd.DataFrame,
        pib: pd.DataFrame,
        keys: list[str],
        new_version: float,
    ) -> AppendPlan:
        """
        Build the final table in memory. Raw MTL values are kept for every
        cell that is not changed, so untouched records are written back as-is.
        Change detection uses the normal Formatting rules, so "1" vs 1.0 or
        "TRUE" vs True are not counted as changes.
        """
        columns = list(mtl.columns)
        data_columns = [c for c in pib.columns if c not in keys]

        # Formatted copies (aligned to the raw rows by position) for comparing.
        mtl_cmp = self._formatted(mtl, len(mtl), "MTL")
        pib_cmp = self._formatted(pib, len(pib), "PI Builder")

        mtl_keys = self._normalized_keys(mtl, keys)
        pib_keys = self._normalized_keys(pib, keys)
        has_key = self._has_key(mtl_keys, keys)

        mtl_position = {
            self._key_tuple(mtl_keys.loc[i]): i for i in mtl_keys.index[has_key]
        }

        table = mtl.copy().astype(object)
        plan = AppendPlan(table=table, blank_key_mtl_rows=int((~has_key).sum()))
        new_rows: list[dict[str, Any]] = []

        for i in pib.index:
            key = self._key_tuple(pib_keys.loc[i])
            label = self._key_label(key)
            m = mtl_position.get(key)

            if m is None:  # INSERT
                row = {c: None for c in columns}
                for c in pib.columns:
                    row[c] = self._raw(pib.at[i, c])
                row[VERSION_COLUMN] = new_version
                new_rows.append(row)
                plan.inserted_keys.append(label)
                continue

            changed = [
                c
                for c in data_columns
                if not self._same(mtl_cmp.at[m, c], pib_cmp.at[i, c])
            ]
            if not changed:  # UNCHANGED - keep the row exactly, Version included
                plan.unchanged_keys.append(label)
                continue

            for c in changed:  # UPDATE - only the changed cells
                if pd.isna(pib_cmp.at[i, c]):
                    plan.cleared_values.append(
                        {"record_key": label, "column": c, "mtl_value": mtl.at[m, c]}
                    )
                table.at[m, c] = self._raw(pib.at[i, c])
            table.at[m, VERSION_COLUMN] = new_version
            plan.updated_keys.append(label)

        if new_rows:
            table = pd.concat(
                [table, pd.DataFrame(new_rows, columns=columns)], ignore_index=True
            )

        # Sort the keyed rows; blank-key MTL rows are kept, placed at the end.
        keyed_mask = self._has_key(self._normalized_keys(table, keys), keys)
        keyed = table.loc[keyed_mask]
        sorted_keyed = self.sorter.sort(keyed)
        if len(sorted_keyed) != len(keyed):
            raise AppendStopped("Sorting the final table failed. See the journal.")
        plan.table = pd.concat(
            [sorted_keyed, table.loc[~keyed_mask]], ignore_index=True
        )[columns]
        return plan

    def _formatted(self, df: pd.DataFrame, expected: int, label: str) -> pd.DataFrame:
        """Formatting copy used only for comparing. Must keep every row."""
        out = self.formatter.format(df.reset_index(drop=True))
        if out.empty:
            raise AppendStopped(
                f"The {label} data could not be formatted for comparing."
            )
        if label == "MTL":  # format() drops blank-key rows; re-align by index
            return out.reindex(range(expected))
        if label == "PI Builder":
            out = self.formatter.normalize_pi_builder_config_strings(out)
        if len(out) != expected:
            raise AppendStopped(
                f"Formatting the {label} data changed the row count "
                f"({expected:,} -> {len(out):,}). Nothing was written."
            )
        return out.reset_index(drop=True)

    @staticmethod
    def _canon(value: Any) -> str | None:
        """
        One spelling per value, so Excel's own conversions are not counted as
        changes: 1 / 1.0 / "1" -> "1", TRUE / "true" -> "true", blank -> None.
        """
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
        if number.is_integer():
            return str(int(number))
        return repr(number)

    @classmethod
    def _same(cls, a: Any, b: Any) -> bool:
        return cls._canon(a) == cls._canon(b)

    @staticmethod
    def _raw(value: Any) -> Any:
        """pd.NA / NaN become None so xlwings writes an empty cell."""
        return None if pd.isna(value) else value

    def _record_plan(self, plan: AppendPlan) -> None:
        o = self.outcome
        o.inserted_keys = plan.inserted_keys
        o.updated_keys = plan.updated_keys
        o.unchanged_keys = plan.unchanged_keys
        o.cleared_value_count = len(plan.cleared_values)
        o.blank_key_mtl_rows = plan.blank_key_mtl_rows
        o.rows_in_mtl_after = len(plan.table)

        self.journal.info(f"Records inserted:  {len(plan.inserted_keys):,}")
        self.journal.info(f"Records updated:   {len(plan.updated_keys):,}")
        self.journal.info(f"Records unchanged: {len(plan.unchanged_keys):,}")

        actions = (
            [(k, "Inserted") for k in plan.inserted_keys]
            + [(k, "Updated") for k in plan.updated_keys]
            + [(k, "Unchanged") for k in plan.unchanged_keys]
        )
        self.reporter.artifacts.save_csv(
            "row_accounting.csv",
            actions,
            "What happened to every PI Builder record",
            headers=["record_key", "action"],
        )
        if plan.cleared_values:
            self.reporter.artifacts.save_csv(
                "cleared_values.csv",
                pd.DataFrame(plan.cleared_values),
                "MTL values cleared because the PI Builder cell was blank",
            )
            msg = (
                f"{len(plan.cleared_values):,} MTL value(s) will be cleared because "
                "the PI Builder cell was blank. Review cleared_values.csv."
            )
            self.journal.warning(msg)
            self._issue("Values cleared by blank input", msg, "review")
        if plan.blank_key_mtl_rows:
            msg = (
                f"{plan.blank_key_mtl_rows:,} existing MTL row(s) have blank keys. "
                "They were kept unchanged and placed at the end of the table."
            )
            self.journal.warning(msg)
            self._issue("MTL rows with blank keys", msg, "warning")
        self.reporter.artifacts.save_csv(
            "mtl_after_append_planned.csv",
            plan.table,
            "The complete MTL table M-WAVE intends to write",
        )

    def _check_invariants(
        self, mtl: pd.DataFrame, plan: AppendPlan, keys: list[str]
    ) -> None:
        """Arithmetic that must hold before anything is written."""
        o = self.outcome
        problems: list[str] = []

        if len(plan.table) != len(mtl) + len(plan.inserted_keys):
            problems.append(
                f"Row count: {len(plan.table):,} planned but "
                f"{len(mtl):,} + {len(plan.inserted_keys):,} inserted expected."
            )
        accounted = (
            len(plan.inserted_keys) + len(plan.updated_keys) + len(plan.unchanged_keys)
        )
        if accounted + o.rows_rejected != o.rows_in_pib:
            problems.append(
                f"Input accounting: {accounted:,} handled + {o.rows_rejected:,} "
                f"rejected does not equal {o.rows_in_pib:,} input rows."
            )
        before = {
            self._key_tuple(r) for _, r in self._normalized_keys(mtl, keys).iterrows()
        }
        after = {
            self._key_tuple(r)
            for _, r in self._normalized_keys(plan.table, keys).iterrows()
        }
        if not before.issubset(after):
            problems.append(f"{len(before - after):,} MTL record(s) would be lost.")

        if problems:
            for p in problems:
                self._issue("Pre-write invariant", p, "critical")
            raise AppendStopped("Safety checks failed: " + " ".join(problems))
        self.journal.info("✅ Pre-write checks passed: every row is accounted for.")

    # -------------------------------------------------------------------------
    # Excel
    # -------------------------------------------------------------------------
    def _write_copy(self, mtl_file_path: Path, table: pd.DataFrame) -> Path | None:
        """
        Copy the MTL file, replace the table in the COPY, save it.
        Returns the copy's path, or None if the user stopped for a filter.
        """
        name = f"{self.metadata.mtl_doc_num}_v{self.outcome.new_version}_appended.xlsx"
        output_path = self.reporter.artifacts.copy_in(
            mtl_file_path,
            name,
            "Copy of the MTL with the appended table (see PDF status)",
        )
        self.journal.info(f"Working copy: {output_path.name}")

        values = table.astype(object).where(table.notna(), None)
        excel = None
        workbook = None
        try:
            excel = xl.App(visible=False, add_book=False)
            excel.display_alerts = False
            workbook = excel.books.open(str(output_path))
            sheet = workbook.sheets[self.metadata.get_worksheet_name()]
            target = sheet.tables[self.metadata.get_table_id()]

            if not self._resolve_filters(sheet, target):
                return None

            target.update(values, index=False)  # resizes the table to fit
            self.journal.info("Table values written to the copy.")
            self._save_with_retry(workbook)
            self.outcome.written_to_mtl = True
            self.outcome.mtl_output_path = output_path
            self.journal.info("Copy saved.")
            return output_path
        finally:
            self._close_excel(workbook, excel)

    def _save_with_retry(self, workbook) -> None:
        for attempt in range(1, SAVE_RETRIES + 1):
            try:
                workbook.save()
                return
            except pywintypes.com_error as e:
                if e.args and e.args[0] == OLE_BUSY and attempt < SAVE_RETRIES:
                    self.journal.warning(f"Excel busy, retrying save ({attempt}).")
                    time.sleep(SAVE_RETRY_DELAY)
                    continue
                raise

    def _close_excel(self, workbook, excel) -> None:
        try:
            if workbook is not None:
                workbook.close()
            if excel is not None:
                excel.quit()
        except Exception as e:
            msg = "Could not close Excel gracefully."
            self.journal.warning(msg)
            self.debug.error(msg + " %s", e, error=e)

    def _table_filtered(self, sheet, target) -> bool:
        """True when rows are hidden by a filter on the table or the sheet."""
        try:
            auto_filter = target.api.AutoFilter
            if auto_filter is not None and auto_filter.FilterMode:
                return True
        except Exception as e:
            self.debug.error("Could not read table AutoFilter: %s", e, error=e)
        try:
            return bool(sheet.api.FilterMode)
        except Exception as e:
            self.debug.error("Could not read sheet FilterMode: %s", e, error=e)
            return True  # unknown -> treat as filtered, the safe answer

    def _resolve_filters(self, sheet, target) -> bool:
        if not self._table_filtered(sheet, target):
            self.outcome.filter_action = "No active filter was found on the table."
            self.journal.info("✅ No active filters on the table.")
            return True

        clear_it = self.notify.ask(
            f"The table on '{sheet.name}' has an active filter (hidden rows).\n\n"
            "M-WAVE can show all rows in its working copy before writing. Your "
            "original MTL file is not changed either way.\n\nClear the filter in "
            "the working copy?",
            title="Active filter detected",
            yes_text="Clear it for me",
            no_text="Stop",
            default=False,
        )
        if not clear_it:
            self.outcome.filter_action = (
                "An active filter was found. The user stopped the run."
            )
            self._issue(
                "Table filter", "Stopped: the MTL table had an active filter.", "error"
            )
            self.journal.warning("Stopped by the user because the table was filtered.")
            return False

        try:
            if target.api.AutoFilter is not None and target.api.AutoFilter.FilterMode:
                target.api.AutoFilter.ShowAllData()
            if sheet.api.FilterMode:
                sheet.api.ShowAllData()
        except Exception as e:
            self.debug.error("Clearing the filter failed: %s", e, error=e)

        if self._table_filtered(sheet, target):
            self.outcome.filter_action = (
                "The filter could not be cleared automatically."
            )
            self._issue("Table filter", self.outcome.filter_action, "error")
            self.journal.error(self.outcome.filter_action)
            return False

        self.outcome.filter_action = "An active filter was cleared in the working copy."
        self.journal.info(self.outcome.filter_action)
        self._issue("Table filter", self.outcome.filter_action, "review")
        return True

    def _verify_readback(self, output_path: Path, planned: pd.DataFrame) -> None:
        """Re-open the saved copy and prove it holds exactly the planned table."""
        self.journal.info("Re-opening the saved copy to verify it...")
        readback = self.extractor.extract_mtl_table(output_path)

        if len(readback) != len(planned):
            self._fail_verification(
                output_path,
                f"Row count in the saved file is {len(readback):,}, "
                f"expected {len(planned):,}.",
            )
            return
        if list(readback.columns) != list(planned.columns):
            self._fail_verification(
                output_path, "Saved table columns differ from the plan."
            )
            return

        # Cell by cell, in written order, using the same canonical spelling
        # as change detection. Raw values are compared, not formatted ones, so
        # blank-key rows are checked too.
        want = planned.reset_index(drop=True).apply(lambda col: col.map(self._canon))
        got = readback.reset_index(drop=True).apply(lambda col: col.map(self._canon))
        diff_rows = (want.fillna("<blank>").values != got.fillna("<blank>").values).any(
            axis=1
        )
        if diff_rows.any():
            self.reporter.artifacts.save_csv(
                "verification_differences.csv",
                readback.loc[diff_rows],
                "Rows in the saved file that differ from the plan",
            )
            self._fail_verification(
                output_path, f"{int(diff_rows.sum()):,} row(s) differ from the plan."
            )
            return

        self.outcome.verified = True
        self.journal.subtitle("VERIFIED: THE SAVED COPY MATCHES THE PLAN EXACTLY")

    def _fail_verification(self, output_path: Path, reason: str) -> None:
        self.outcome.verified = False
        bad = output_path.with_name(output_path.stem + "_UNVERIFIED_DO_NOT_USE.xlsx")
        try:
            output_path.rename(bad)
            self.outcome.mtl_output_path = bad
            for artifact in self.reporter.artifacts.saved:  # keep the list honest
                if artifact.path == output_path:
                    artifact.path = bad
                    artifact.description = "UNVERIFIED copy of the MTL. Do not use."
        except OSError as e:
            self.debug.error("Could not rename unverified copy: %s", e, error=e)
        msg = f"Read-back verification failed: {reason}"
        self.journal.error_banner("VERIFICATION FAILED - DO NOT USE THE OUTPUT FILE")
        self.journal.error(msg)
        self._issue("Read-back verification", msg, "critical")
        self.notify.error(
            msg + "\n\nThe output file was marked DO NOT USE.", "Verification failed"
        )

    # -------------------------------------------------------------------------
    def _issue(self, check: str, detail: str, severity: str) -> None:
        self.outcome.issues.append(ReportIssue(check, detail, severity))

    def _build_pdf(
        self, request: ProcessorRequest, status: PDFReportStatus
    ) -> AppendPDFTemplate:
        o = self.outcome
        report = self.reporter.report
        artifacts: list[Artifact] = list(self.reporter.artifacts.saved)
        return AppendPDFTemplate(
            title=report.title,
            subtitle=report.subtitle,
            report_id=report.id,
            user=report.user,
            created_date=report.started_at,
            status=status,
            mtl_source=request.mtl_file_path,
            pib_source=request.pib_file_path,
            worksheet_name=request.mtl_worksheet_name,
            ignored_filter=request.filter or None,
            new_version=o.new_version,
            rows_in_mtl_before=o.rows_in_mtl_before,
            rows_in_pib=o.rows_in_pib,
            rows_rejected=o.rows_rejected,
            rows_in_mtl_after=o.rows_in_mtl_after,
            rows_updated=len(o.updated_keys),
            rows_appended=len(o.inserted_keys),
            rows_matched_unchanged=len(o.unchanged_keys),
            blank_key_mtl_rows=o.blank_key_mtl_rows,
            cleared_value_count=o.cleared_value_count,
            updated_keys=o.updated_keys,
            appended_keys=o.inserted_keys,
            key_columns=o.key_columns,
            issues=o.issues
            + self.extractor.report_issues
            + self.formatter.report_issues,
            artifacts=artifacts,
            filter_action=o.filter_action,
            written_to_mtl=o.written_to_mtl,
            verified=o.verified,
            mtl_output_path=o.mtl_output_path,
        )
