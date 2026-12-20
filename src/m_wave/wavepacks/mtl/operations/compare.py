# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
Compare a prepared MTL table with a prepared PI Builder table.

    result = TableComparison(table, reporter).run(mtl, pi_builder, check_security=True)
    result.status        PASS / FAIL / ERRORED
    result.issues        why, when it is not PASS
    result.records_...   counts and samples for the PDF

How it works:
    1. Key columns are checked and every column name is lower-cased.
    2. Security string columns are split off (checked separately, step 6),
       or dropped for manual review when security checking is off.
       Columns configured as "always excluded" are dropped.
    3. DataComPy joins the two tables on the key columns and compares every
       other column cell by cell.
    4. Records found on one side only are saved to CSV.
    5. Every differing cell becomes one row of comparison_by_column.csv.
    6. Security strings are compared per principal (see security.py).
    7. Status:  FAIL     a definite difference was found
                ERRORED  the result is incomplete (unparseable security
                         strings, or records/columns on one side only)
                PASS     otherwise

The result is built fresh for every run; nothing carries over between runs.
"""

from __future__ import annotations

from collections.abc import Hashable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import datacompy
import pandas as pd

from m_wave.core.reporting.issues import ReportIssue, RunStopped, Severity
from m_wave.core.reporting.reporter import Reporter
from m_wave.core.reporting.status import RunStatus
from m_wave.wavepacks.mtl.config import TableContext
from m_wave.wavepacks.mtl.operations.formatting import log_shape_differences
from m_wave.wavepacks.mtl.operations.security import (
    SecurityStringChecker,
    SecurityStringComparison,
)

MTL_NAME = "MTL"
PI_NAME = "PI Builder"
MTL_SUFFIX = f"_{MTL_NAME}"
PI_SUFFIX = f"_{PI_NAME}"
MATCH_SUFFIX = "_match"

# The journal lists each difference up to this many; the CSVs have them all.
JOURNAL_DIFFERENCE_LIMIT = 256


# ----------------------------------------------------------------------
# Results (read by the PDF report)
# ----------------------------------------------------------------------
@dataclass(frozen=True)
class CellDifference:
    """One cell that differs between the MTL and PI Builder."""

    record_key: str
    column: str
    mtl_value: str | None  # None = blank
    pi_value: str | None

    @property
    def one_side_blank(self) -> bool:
        return self.mtl_value is None or self.pi_value is None


@dataclass(frozen=True)
class ColumnDifferenceCount:
    column: str
    difference_count: int
    blank_in_mtl: int
    blank_in_pi: int


@dataclass(frozen=True)
class SecurityDifference:
    """One principal that failed a security check."""

    record_name: str
    column: str
    principal: str
    mtl_setting: str
    pi_setting: str
    matrix_setting: str
    finding: str


@dataclass
class SecuritySummary:
    checking_enabled: bool = True
    columns: list[str] = field(default_factory=list)  # security columns in both tables
    records_checked: int = 0
    records_failing: int = 0
    strings_checked: int = 0
    mtl_pi_mismatches: int = 0
    matrix_failures: int = 0
    unreadable_strings: int = 0
    differences: list[SecurityDifference] = field(default_factory=list)

    @property
    def performed(self) -> bool:
        return self.checking_enabled and bool(self.columns)

    @property
    def failed(self) -> bool:
        return self.performed and (
            self.mtl_pi_mismatches > 0 or self.matrix_failures > 0
        )

    @property
    def incomplete(self) -> bool:
        return self.unreadable_strings > 0

    @property
    def passed(self) -> bool:
        return self.records_failing == 0 and self.unreadable_strings == 0


@dataclass
class ComparisonResult:
    status: RunStatus = RunStatus.NONE
    issues: list[ReportIssue] = field(default_factory=list)
    records_compared: int = 0
    records_differing: int = 0
    only_in_pi: int = 0  # records missing from the MTL
    only_in_mtl: int = 0  # records missing from PI Builder
    column_counts: list[ColumnDifferenceCount] = field(default_factory=list)
    differences: list[CellDifference] = field(default_factory=list)
    security: SecuritySummary = field(default_factory=SecuritySummary)
    differences_csv: Path | None = None

    @property
    def records_matching(self) -> int:
        return self.records_compared - self.records_differing


# ----------------------------------------------------------------------
@dataclass
class _SplitTables:
    keys: list[str]
    mtl: pd.DataFrame
    pi: pd.DataFrame
    security_columns: list[str] = field(default_factory=list)
    mtl_security: pd.DataFrame = field(default_factory=pd.DataFrame)
    pi_security: pd.DataFrame = field(default_factory=pd.DataFrame)


class TableComparison:
    """Create one per run."""

    def __init__(self, table: TableContext, reporter: Reporter) -> None:
        self.table = table
        self.reporter = reporter
        self.journal = reporter.journal
        self.security_checker = SecurityStringChecker(table, reporter)
        self.result = ComparisonResult()

    def run(
        self, mtl: pd.DataFrame, pi_builder: pd.DataFrame, check_security: bool
    ) -> ComparisonResult:
        result = self.result
        result.security.checking_enabled = check_security

        log_shape_differences(mtl, pi_builder, self.reporter)
        split = self._split_columns(mtl, pi_builder, check_security)
        comparison = self._run_datacompy(split)
        self._save_one_sided_records(comparison)
        compared_columns = self._compared_columns(comparison)
        differences = self._cell_differences(comparison, compared_columns, split.keys)

        security_results = self._compare_security(split)
        self._save_artifacts(comparison, differences, security_results)

        result.status = self._decide_status(comparison, differences)
        self._fill_counts(comparison, differences, split.keys)
        self._journal_outcome(comparison, differences, split.keys)
        result.issues.extend(self.security_checker.issues)
        return result

    # ------------------------------------------------------------------
    # 1-2. Columns
    # ------------------------------------------------------------------
    def _split_columns(
        self, mtl: pd.DataFrame, pi_builder: pd.DataFrame, check_security: bool
    ) -> _SplitTables:
        keys = [key.lower() for key in self.table.rules.index_keys]
        # Lower-case up front so names line up with DataComPy's own.
        mtl = mtl.rename(columns=str.lower)
        pi = pi_builder.rename(columns=str.lower)

        missing = [k for k in keys if k not in mtl.columns or k not in pi.columns]
        if missing:
            raise RunStopped(
                "Checking key columns",
                f"Key column(s) missing from one or both tables: {', '.join(missing)}.",
            )

        security_columns = [c.lower() for c in self.table.columns.security_string]
        if check_security:
            shared = [
                c for c in security_columns if c in mtl.columns and c in pi.columns
            ]
            split = _SplitTables(
                keys,
                mtl.drop(columns=shared),
                pi.drop(columns=shared),
                shared,
                mtl[[*keys, *shared]].copy(),
                pi[[*keys, *shared]].copy(),
            )
        else:
            mtl, pi = self._drop_columns(
                mtl,
                pi,
                keys,
                security_columns,
                "Security string checking is OFF. These columns are EXCLUDED from "
                "this comparison and must be reviewed by hand:",
            )
            split = _SplitTables(keys, mtl, pi)

        split.mtl, split.pi = self._drop_columns(
            split.mtl,
            split.pi,
            keys,
            [c.lower() for c in self.table.columns.excluded],
            "These columns are ALWAYS EXCLUDED from comparisons, by design:",
        )
        return split

    def _drop_columns(
        self,
        mtl: pd.DataFrame,
        pi: pd.DataFrame,
        keys: list[str],
        columns: list[str],
        message: str,
    ) -> tuple[pd.DataFrame, pd.DataFrame]:
        present = sorted(
            (set(columns) & (set(mtl.columns) | set(pi.columns))) - set(keys)
        )
        if not present:
            return mtl, pi
        self.journal.warning(message)
        for column in present:
            self.journal.warning(f"\t- {column}")
        return mtl.drop(columns=present, errors="ignore"), pi.drop(
            columns=present, errors="ignore"
        )

    # ------------------------------------------------------------------
    # 3-5. DataComPy
    # ------------------------------------------------------------------
    def _run_datacompy(self, split: _SplitTables) -> datacompy.PandasCompare:
        self.journal.heading("Comparing records")
        try:
            return datacompy.PandasCompare(
                split.mtl,
                split.pi,
                join_columns=split.keys,
                df1_name=MTL_NAME,
                df2_name=PI_NAME,
            )
        except Exception as error:
            raise RunStopped(
                "Comparing records",
                f"DataComPy could not compare the tables: {error}",
                Severity.CRITICAL,
            ) from error

    def _save_one_sided_records(self, comparison: datacompy.PandasCompare) -> None:
        self.journal.heading("Records found on one side only")
        artifacts = self.reporter.artifacts
        artifacts.save_csv(
            "mtl_non_matching_records.csv",
            comparison.df1_unq_rows,
            "MTL/CMD records with no matching PI Builder record",
        )
        artifacts.save_csv(
            "pi_builder_non_matching_records.csv",
            comparison.df2_unq_rows,
            "PI Builder records with no matching MTL/CMD record",
        )
        if comparison.df1_unq_rows.empty and comparison.df2_unq_rows.empty:
            self.journal.info("✅ Every record has a partner on the other side.")
            return
        if not comparison.df1_unq_rows.empty:
            self.journal.warning(
                f"{len(comparison.df1_unq_rows):,} record(s) exist only in the MTL. "
                "See mtl_non_matching_records.csv"
            )
        if not comparison.df2_unq_rows.empty:
            self.journal.warning(
                f"{len(comparison.df2_unq_rows):,} record(s) exist only in PI Builder. "
                "See pi_builder_non_matching_records.csv"
            )

    @staticmethod
    def _compared_columns(comparison: datacompy.PandasCompare) -> list[str]:
        """Columns DataComPy compared, read from its <column>_match flags."""
        both = comparison.intersect_rows
        compared = [
            column[: -len(MATCH_SUFFIX)]
            for column in both.columns
            if column.endswith(MATCH_SUFFIX)
            and f"{column[: -len(MATCH_SUFFIX)]}{MTL_SUFFIX}" in both.columns
            and f"{column[: -len(MATCH_SUFFIX)]}{PI_SUFFIX}" in both.columns
        ]
        if not compared:
            raise RunStopped(
                "Comparing records",
                "No column could be compared on the matching records. Check that the "
                "tables share columns other than the keys.",
            )
        return compared

    @staticmethod
    def _cell_differences(
        comparison: datacompy.PandasCompare,
        compared_columns: list[str],
        keys: list[str],
    ) -> pd.DataFrame:
        """One row per differing cell, on records found in both tables."""
        both = comparison.intersect_rows
        rows: list[dict[str, Any]] = []
        for column in compared_columns:
            differing = both.loc[~both[f"{column}{MATCH_SUFFIX}"].astype(bool)]
            for position in differing.index:
                row = {key: both.at[position, key] for key in keys}
                row["column"] = column
                row[MTL_NAME] = display_text(both.at[position, f"{column}{MTL_SUFFIX}"])
                row[PI_NAME] = display_text(both.at[position, f"{column}{PI_SUFFIX}"])
                rows.append(row)
        return pd.DataFrame(rows, columns=[*keys, "column", MTL_NAME, PI_NAME])

    # ------------------------------------------------------------------
    # 6. Security strings
    # ------------------------------------------------------------------
    def _compare_security(self, split: _SplitTables) -> list[SecurityStringComparison]:
        summary = self.result.security
        summary.columns = list(split.security_columns)
        self.journal.heading("Security strings")
        if not summary.checking_enabled:
            self.journal.warning(
                "Security string checking is off. Security columns were excluded "
                "and need a manual review."
            )
            return []
        if not split.security_columns:
            self.journal.info(
                "✅ This table has no security string columns to compare."
            )
            return []

        self.journal.info(
            "Security strings are compared per principal and permission (not as "
            "text), and the PI Builder values are checked against the security matrix."
        )
        try:
            paired = split.mtl_security.merge(
                split.pi_security,
                on=split.keys,
                how="inner",
                suffixes=(MTL_SUFFIX, PI_SUFFIX),
                validate="one_to_one",
            )
        except (pd.errors.MergeError, ValueError, TypeError) as error:
            message = (
                "Security strings could not be paired by the key columns. Duplicate "
                "or incompatible key values may be present."
            )
            self.result.issues.append(ReportIssue("Pairing security strings", message))
            self.journal.error(message)
            self.reporter.debug.error("Security pairing failed", error=error)
            summary.unreadable_strings += 1
            return []

        compared: list[SecurityStringComparison] = []
        records_checked: set[str] = set()
        records_failing: set[str] = set()
        for row in paired.to_dict(orient="records"):
            record_name = self._record_name(row, split.keys)
            record_key = " | ".join(display_text(row[key]) for key in split.keys)
            for column in split.security_columns:
                mtl_text = display_text(row[f"{column}{MTL_SUFFIX}"])
                pi_text = display_text(row[f"{column}{PI_SUFFIX}"])
                if not mtl_text and not pi_text:
                    continue
                summary.strings_checked += 1
                records_checked.add(record_key)
                outcome = self.security_checker.compare(
                    record_name, column, mtl_text, pi_text
                )
                if outcome is None:
                    summary.unreadable_strings += 1
                    continue
                compared.append(outcome)
                if not outcome.mtl_matches_pi:
                    summary.mtl_pi_mismatches += 1
                if not outcome.pi_matches_matrix:
                    summary.matrix_failures += 1
                if not outcome.passes:
                    records_failing.add(record_key)

        summary.records_checked = len(records_checked)
        summary.records_failing = len(records_failing)
        summary.differences = self._security_differences(compared)
        self._journal_security_summary(summary)
        return compared

    def _security_differences(
        self, compared: list[SecurityStringComparison]
    ) -> list[SecurityDifference]:
        differences = []
        for comparison in compared:
            for s in comparison.principals:
                findings = []
                if s.mtl_effective != s.pi_effective:
                    findings.append("MTL/CMD and PI differ")
                if s.pi_effective != s.matrix:
                    findings.append("PI does not match the matrix")
                if findings:
                    differences.append(
                        SecurityDifference(
                            comparison.record_name,
                            comparison.column_name,
                            s.principal,
                            s.mtl_effective,
                            s.pi_effective,
                            s.matrix,
                            "; ".join(findings),
                        )
                    )
        return differences

    def _journal_security_summary(self, summary: SecuritySummary) -> None:
        self.journal.info(f"Security strings compared: {summary.strings_checked:,}")
        if summary.unreadable_strings:
            self.journal.error("⛔ One or more security strings could not be read.")
        if summary.mtl_pi_mismatches:
            self.journal.error("⛔ MTL/CMD security strings do not match PI Builder.")
        if summary.matrix_failures:
            self.journal.error(
                "⛔ PI Builder security strings do not satisfy the matrix."
            )
        if summary.passed:
            self.journal.info(
                "✅ Security strings match and satisfy the security matrix."
            )

    # ------------------------------------------------------------------
    # 7. Status, counts, artifacts and the journal
    # ------------------------------------------------------------------
    def _save_artifacts(
        self,
        comparison: datacompy.PandasCompare,
        differences: pd.DataFrame,
        security_results: list[SecurityStringComparison],
    ) -> None:
        artifacts = self.reporter.artifacts
        if self.result.security.performed:
            artifacts.save_csv(
                "compared_security_strings.csv",
                self.security_checker.comparison_table(security_results),
                "Every compared security permission, with MTL, PI and matrix values",
            )
        self.result.differences_csv = artifacts.save_csv(
            "comparison_by_column.csv",
            differences,
            "One row per differing cell (record key, column, MTL value, PI value)",
        )
        artifacts.save_csv(
            "comparison_by_record.csv",
            comparison.all_mismatch(ignore_matching_cols=True),
            "One row per differing record, with every differing column side by side",
        )

    def _decide_status(
        self, comparison: datacompy.PandasCompare, differences: pd.DataFrame
    ) -> RunStatus:
        security = self.result.security
        if not differences.empty or security.failed:
            return RunStatus.FAIL
        if security.incomplete:
            self.result.issues.append(
                ReportIssue(
                    "Security strings",
                    "Some security strings could not be read, so the security result "
                    "is incomplete.",
                )
            )
            return RunStatus.ERRORED
        if not comparison.matches():
            self.result.issues.append(
                ReportIssue(
                    "Unmatched records or columns",
                    "Every record found in both tables matches, but some records or "
                    "columns exist on one side only. See the *_non_matching_records.csv "
                    "files and the DataComPy report in journal.log.",
                )
            )
            return RunStatus.ERRORED
        return RunStatus.PASS

    def _fill_counts(
        self,
        comparison: datacompy.PandasCompare,
        differences: pd.DataFrame,
        keys: list[str],
    ) -> None:
        result = self.result
        result.records_compared = len(comparison.intersect_rows)
        result.only_in_pi = len(comparison.df2_unq_rows)
        result.only_in_mtl = len(comparison.df1_unq_rows)
        if differences.empty:
            return

        result.records_differing = len(differences[keys].drop_duplicates())
        for column, group in differences.groupby("column", sort=False):
            result.column_counts.append(
                ColumnDifferenceCount(
                    column=str(column),
                    difference_count=len(group),
                    blank_in_mtl=int((group[MTL_NAME] == "").sum()),
                    blank_in_pi=int((group[PI_NAME] == "").sum()),
                )
            )
        # Worst columns first, so the reader sees the real problem on page one.
        result.column_counts.sort(
            key=lambda count: (-count.difference_count, count.column)
        )
        for _, row in differences.iterrows():
            result.differences.append(
                CellDifference(
                    record_key=" | ".join(display_text(row[key]) for key in keys),
                    column=str(row["column"]),
                    mtl_value=row[MTL_NAME] or None,
                    pi_value=row[PI_NAME] or None,
                )
            )

    def _journal_outcome(
        self,
        comparison: datacompy.PandasCompare,
        differences: pd.DataFrame,
        keys: list[str],
    ) -> None:
        status = self.result.status
        if status is RunStatus.PASS:
            self.journal.subtitle("COMPARISON IS SOUND")
            self.journal.info(
                "Because the comparison is sound, the comparison files are empty."
            )
            return

        if status is RunStatus.FAIL:
            self.journal.error_banner("COMPARISON FAILED")
            if not differences.empty:
                self._journal_differences(differences, keys)
            if self.result.security.failed:
                self.journal.error(
                    "Security string differences were found. "
                    "See compared_security_strings.csv."
                )
            return

        self.journal.error_banner("COMPARISON COMPLETED WITH PROBLEM RECORDS")
        if not comparison.matches():
            self.journal.info("Full DataComPy report:")
            for line in comparison.report().splitlines():
                self.journal.error(line)

    def _journal_differences(self, differences: pd.DataFrame, keys: list[str]) -> None:
        self.journal.info(f"{len(differences):,} differing cell(s):")
        if len(differences) > JOURNAL_DIFFERENCE_LIMIT:
            self.journal.warning(
                f"More than {JOURNAL_DIFFERENCE_LIMIT} differences: they are not listed "
                "here. See comparison_by_column.csv."
            )
        else:
            key_width = max(len(key) for key in keys)
            name_width = max(len(MTL_NAME), len(PI_NAME))
            groups = differences.groupby(keys, dropna=False, sort=False)
            for number, (key_values, group) in enumerate(groups, start=1):
                key_values = (
                    key_values if isinstance(key_values, tuple) else (key_values,)
                )
                self.journal.divider()
                self.journal.error(f"Record {number}:")
                for key, value in zip(keys, key_values, strict=True):
                    self.journal.error(f"  {key:>{key_width}}: {display_text(value)}")
                for _, row in group.iterrows():
                    self.journal.error_divider()
                    self.journal.error(f"{'Column':>{key_width}}: {row['column']}")
                    self.journal.error(f"    {MTL_NAME:>{name_width}}: {row[MTL_NAME]}")
                    self.journal.error(f"    {PI_NAME:>{name_width}}: {row[PI_NAME]}")

        self.journal.divider()
        self.journal.error("Differences by column:")
        counts = differences["column"].value_counts()
        width = max(len(str(column)) for column in counts.index)
        for column, count in counts.items():
            self.journal.error(f"  {column!s:>{width}}: {count}")

    @staticmethod
    def _record_name(row: Mapping[Hashable, Any], keys: list[str]) -> str:
        if "name" in keys:
            return display_text(row["name"])
        return ", ".join(f"{key}={display_text(row[key])}" for key in keys)


def display_text(value: Any) -> str:
    """A cell as text for people: blanks (None, NaN, <NA>, '  ') become ''."""
    if value is None:
        return ""
    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):  # list-like values
        pass
    return str(value).strip()
