# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
Reading the two inputs, and the MTL revision.

    read_mtl_table(path, table)          -> DataFrame   (openpyxl, no Excel needed)
    read_pi_builder_csv(path, table, r)  -> DataFrame
    read_last_revision(path)             -> "23"        (openpyxl, no Excel needed)

Every reader raises ``RunStopped`` with a clear reason instead of returning an
empty table, so a failed read can never look like "no data".
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from m_wave.core.app_info import DISPLAY_DATETIME_FORMAT
from m_wave.core.reporting.issues import RunStopped, Severity
from m_wave.core.reporting.reporter import Reporter
from m_wave.wavepacks.mtl.config import TableContext
from m_wave.wavepacks.mtl.operations.workbook import WorkbookError, read_table

EXCEL_EPOCH = pd.Timestamp("1899-12-30")  # Excel's day 0 for serial dates
REVISION_SHEET_NAME = "Revision History"


# ----------------------------------------------------------------------
# MTL workbook
# ----------------------------------------------------------------------
def read_mtl_table(path: Path, table: TableContext) -> pd.DataFrame:
    """The configured Excel table, read straight from the file (Excel not needed)."""
    try:
        frame = read_table(path, table.worksheet.name, table.worksheet.table_id)
    except WorkbookError as error:
        raise RunStopped(
            "Reading the MTL table", str(error), Severity.CRITICAL
        ) from error

    if frame.empty:
        raise RunStopped(
            "Reading the MTL table",
            f"Table {table.worksheet.table_id} on {table.worksheet.name!r} is empty.",
        )
    return normalize_datetime_columns(frame, table.columns.datetime)


def read_last_revision(path: Path) -> str:
    """
    The last revision number in the workbook's 'Revision History' sheet.

    Column A holds whole-number revisions (cells may be merged vertically),
    A1 is a title, data starts at A2, and the last entry is the last filled
    cell before the first blank. Raises ValueError with a reason.
    """
    import openpyxl

    workbook = openpyxl.load_workbook(path, data_only=True)
    try:
        sheet = next(
            (
                workbook[name]
                for name in workbook.sheetnames
                if REVISION_SHEET_NAME.lower() in name.lower()
            ),
            None,
        )
        if sheet is None:
            raise ValueError(
                f"No '{REVISION_SHEET_NAME}' sheet. Sheets: {', '.join(workbook.sheetnames)}"
            )

        # In a merged range only the top-left cell holds the value.
        merged_value: dict[tuple[int, int], object] = {}
        for merged in sheet.merged_cells.ranges:
            value = sheet.cell(merged.min_row, merged.min_col).value
            for row in range(merged.min_row, merged.max_row + 1):
                for col in range(merged.min_col, merged.max_col + 1):
                    merged_value[(row, col)] = value

        last_value: object = None
        for row in range(2, sheet.max_row + 2):
            value = merged_value.get((row, 1), sheet.cell(row, 1).value)
            if value is None or str(value).strip() == "":
                if last_value is not None:
                    break
                continue
            last_value = value
    finally:
        workbook.close()

    if last_value is None:
        raise ValueError(f"No revision found in column A of '{REVISION_SHEET_NAME}'.")
    if isinstance(last_value, float) and last_value.is_integer():
        return str(int(last_value))
    return str(last_value).strip()


# ----------------------------------------------------------------------
# PI Builder CSV
# ----------------------------------------------------------------------
def read_pi_builder_csv(
    path: Path, table: TableContext, reporter: Reporter
) -> pd.DataFrame:
    """
    The PI Builder export. Tries UTF-8 first; if that fails, reads it as
    Latin-1, repairs the degree signs, and saves the repaired copy as an artifact.
    """

    def read(encoding: str) -> pd.DataFrame:
        return pd.read_csv(
            path, na_values=[""], keep_default_na=False, encoding=encoding
        )

    try:
        frame = read("utf-8")
    except UnicodeDecodeError:
        reporter.journal.warning(
            "The PI Builder CSV is not UTF-8. Reading it as Latin-1 and repairing "
            "known symbols (°C, °F)."
        )
        try:
            frame = read("latin-1")
        except (UnicodeDecodeError, pd.errors.ParserError) as error:
            raise RunStopped(
                "Reading the PI Builder CSV",
                "The CSV could not be read. Open it in Excel and save it as "
                f"'CSV UTF-8', then try again. ({error})",
                Severity.CRITICAL,
            ) from error
        frame = frame.replace({"\ufffdC": "°C", "\ufffdF": "°F"}, regex=False)
        reporter.artifacts.save_csv(
            "pi_builder_input_fixed.csv", frame, "PI Builder CSV with repaired symbols"
        )
    except pd.errors.ParserError as error:
        raise RunStopped(
            "Reading the PI Builder CSV",
            f"The CSV is not valid: {error}",
            Severity.CRITICAL,
        ) from error

    if frame.empty:
        raise RunStopped("Reading the PI Builder CSV", f"{path.name} has no data rows.")
    return normalize_datetime_columns(frame, table.columns.datetime)


# ----------------------------------------------------------------------
# Dates
# ----------------------------------------------------------------------
def normalize_datetime_columns(
    frame: pd.DataFrame, datetime_columns: tuple[str, ...]
) -> pd.DataFrame:
    result = frame.copy()
    for column in datetime_columns:
        if column in result.columns:
            result[column] = normalize_datetime_values(result[column])
    return result


def normalize_datetime_values(values: pd.Series) -> pd.Series:
    """
    Turn a column of mixed date values into real datetimes:
    datetimes (rounded to the second), Excel serial numbers (as numbers or
    text), and text in the display format "19-Dec-2026 08:45:16" or any other
    format pandas recognises. Blanks become NaT.
    """
    if pd.api.types.is_datetime64_any_dtype(values):
        return values.dt.round("s")

    text = values.astype("string").str.strip()
    result = pd.Series(pd.NaT, index=values.index, dtype="datetime64[ns]")
    is_blank = text.isna() | text.eq("")

    as_number = pd.to_numeric(text, errors="coerce")
    is_serial = as_number.notna() & ~is_blank
    if is_serial.any():
        result.loc[is_serial] = EXCEL_EPOCH + pd.to_timedelta(
            as_number.loc[is_serial], unit="D"
        )

    is_text = ~is_serial & ~is_blank
    if is_text.any():
        parsed = pd.to_datetime(
            text.loc[is_text], format=DISPLAY_DATETIME_FORMAT, errors="coerce"
        )
        not_parsed = parsed.isna()
        if not_parsed.any():
            fallback = parsed.index[not_parsed]
            parsed.loc[fallback] = pd.to_datetime(text.loc[fallback], errors="coerce")
        result.loc[is_text] = parsed
    return result
