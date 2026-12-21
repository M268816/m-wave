# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
Formatting: make the MTL table and the PI Builder CSV comparable, cell by cell.

Excel and PI Builder write the same value in different ways (1 vs 1.0 vs "1",
TRUE vs "true", serial dates vs text dates, extra spaces). ``format_table``
turns every cell into one canonical text form:

    numbers     12.0 -> "12", 0.0 -> "0", 13.2 -> "13.2"
    booleans    TRUE / true / True -> "True"
    dates       -> "19-Dec-2026 08:45:16"
    whitespace  runs of spaces/newlines -> one space, trimmed
    blanks      "", " ", None, NaN -> <NA>

Then ``conform_columns`` makes the PI Builder columns match the MTL columns,
because the MTL is the one source of truth.

Every function returns a NEW DataFrame; inputs are never changed in place.
Problems raise RunStopped with a reason the PDF can show.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd

from m_wave.core.app_info import DISPLAY_DATETIME_FORMAT
from m_wave.core.reporting.issues import RunStopped
from m_wave.core.reporting.reporter import Reporter
from m_wave.wavepacks.mtl.config import TableContext, TableType

VERSION_COLUMN = "Version"

# Spellings that mean the same thing. Blank strings become <NA>.
_CANONICAL_TEXT: dict[Any, Any] = {
    "TRUE": "True",
    "True": "True",
    "true": "True",
    "FALSE": "False",
    "False": "False",
    "false": "False",
    "": pd.NA,
    " ": pd.NA,
}
_JUNK_COLUMN_NAMES = ["", " ", None, "none", "nan", "None"]


def format_table(
    frame: pd.DataFrame, table: TableContext, reporter: Reporter, label: str
) -> pd.DataFrame:
    """
    Return a copy of ``frame`` with every cell in canonical text form (dtype
    "string"). Rows whose key columns are ALL blank are saved as an artifact
    and dropped. ``label`` ("MTL" / "PI Builder") names the table in messages.
    """
    if frame.empty:
        raise RunStopped(
            f"Formatting the {label} table", f"The {label} table is empty."
        )

    keys = list(table.rules.index_keys)
    result = drop_junk_columns(frame)
    result = normalize_key_columns(result, keys)
    _save_rows_without_keys(result, keys, reporter, label)
    result = _drop_rows_without_keys(result, keys)
    result = _format_datetime_columns(result, table.columns.datetime)
    result = _format_numeric_columns(result, table.columns.numeric)
    result = _blank_cells_to_na(result, keys)

    other_columns = [column for column in result.columns if column not in keys]
    result[other_columns] = result[other_columns].replace(_CANONICAL_TEXT)
    result = _normalize_whitespace(result)
    result = normalize_key_columns(result, keys)
    return result.astype("string")


def conform_columns(
    mtl: pd.DataFrame, pi_builder: pd.DataFrame, table: TableContext, reporter: Reporter
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Make the PI Builder columns match the MTL columns (names, order, types).

    * ``Version`` is dropped from both: M-WAVE manages it.
    * GxP tables: classic columns missing from the CSV are added as blanks.
    * PI Builder columns the MTL does not have are dropped (and listed).
    * MTL columns the CSV does not have stop the run: they cannot be compared.
    """
    journal = reporter.journal
    mtl_only = [col for col in table.worksheet.mtl_only_columns if col in mtl.columns]
    if mtl_only:
        journal.info(
            f"MTL-only columns that shall not be compared: {', '.join(mtl_only)}"
        )

    mtl = mtl.drop(columns=mtl_only)
    pi_builder = pi_builder.drop(columns=mtl_only, errors="ignore")
    pi_builder = _add_classic_gxp_columns(pi_builder, table, reporter)

    if list(mtl.columns) == list(pi_builder.columns) and (
        mtl.dtypes.equals(pi_builder.dtypes)
    ):
        journal.info("Columns are aligned. Continuing...")
        return mtl, pi_builder

    journal.warning("Columns are not aligned. They will be aligned to the MTL.")
    log_shape_differences(mtl, pi_builder, reporter)

    missing_from_csv = [c for c in mtl.columns if c not in pi_builder.columns]
    if missing_from_csv:
        raise RunStopped(
            "Conforming columns",
            "The PI Builder CSV is missing MTL column(s): "
            f"{', '.join(map(str, missing_from_csv))}. Check that the correct CSV "
            "and worksheet were selected.",
        )

    extra_in_csv = [c for c in pi_builder.columns if c not in mtl.columns]
    if extra_in_csv:
        journal.warning("PI Builder columns not in the MTL (not compared):")
        for number, column in enumerate(extra_in_csv):
            journal.warning(f"    {number}: {column}")

    pi_builder = pi_builder[list(mtl.columns)].copy()
    for column in pi_builder.columns:
        pi_builder[column] = pi_builder[column].astype(mtl[column].dtype)
    journal.info(f"✅ {len(mtl.columns)} columns aligned to the MTL.")
    journal.info(f"Columns compared: {list(pi_builder.columns)}")
    return mtl, pi_builder


def normalize_key_columns(frame: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    """
    Key columns: collapse whitespace, trim, and make blanks <NA>. Literal
    values such as "N/A" or "None" are kept: they can be real names.
    """
    result = frame.copy()
    for key in keys:
        if key not in result.columns:
            continue
        values = (
            result[key]
            .astype("string")
            .str.replace(r"\s+", " ", regex=True)
            .str.strip()
        )
        result[key] = values.mask(values.eq(""), pd.NA)
    return result


def remove_excel_text_prefix(frame: pd.DataFrame, table: TableContext) -> pd.DataFrame:
    """
    PI Builder writes some configuration strings with Excel's text marker, a
    leading apostrophe ('). Remove it from the configured columns.
    """
    result = frame.copy()
    for column in table.columns.configuration_string:
        if column in result.columns:
            result[column] = result[column].map(
                lambda value: (
                    value[1:]
                    if isinstance(value, str) and value.startswith("'")
                    else value
                )
            )
    return result


def drop_junk_columns(frame: pd.DataFrame) -> pd.DataFrame:
    """Remove columns with empty names and Excel's 'Unnamed: 3' columns."""
    result = frame.drop(columns=_JUNK_COLUMN_NAMES, errors="ignore")
    unnamed = [
        c for c in result.columns if isinstance(c, str) and "unnamed" in c.lower()
    ]
    return result.drop(columns=unnamed, errors="ignore")


def log_shape_differences(
    mtl: pd.DataFrame, pi_builder: pd.DataFrame, reporter: Reporter
) -> None:
    """Write the row and column counts of both tables to the journal."""
    journal = reporter.journal
    journal.info(f"MTL:        {mtl.shape[0]:,} rows, {mtl.shape[1]} columns")
    journal.info(
        f"PI Builder: {pi_builder.shape[0]:,} rows, {pi_builder.shape[1]} columns"
    )
    for name, mtl_count, csv_count in (
        ("row", mtl.shape[0], pi_builder.shape[0]),
        ("column", mtl.shape[1], pi_builder.shape[1]),
    ):
        if mtl_count == csv_count:
            journal.info(f"{name.capitalize()} counts match.")
        else:
            larger, smaller = (
                ("MTL", "PI Builder")
                if mtl_count > csv_count
                else ("PI Builder", "MTL")
            )
            journal.warning(
                f"{larger} has {abs(mtl_count - csv_count):,} more {name}s than {smaller}."
            )


# ----------------------------------------------------------------------
# Steps of format_table
# ----------------------------------------------------------------------
def _save_rows_without_keys(
    frame: pd.DataFrame, keys: list[str], reporter: Reporter, label: str
) -> None:
    missing = [key for key in keys if key not in frame.columns]
    if missing:
        raise RunStopped(
            f"Formatting the {label} table",
            f"The {label} table has no key column(s): {', '.join(missing)}. "
            "Check that the correct file and worksheet were selected.",
        )
    key_values = frame[keys]
    blank = key_values.isna() | key_values.apply(
        lambda column: column.astype("string").str.strip().eq("").fillna(False)
    )
    rows_without_keys = frame.loc[blank.all(axis=1)]
    if rows_without_keys.empty:
        return
    file_label = label.lower().replace(" ", "_")
    reporter.artifacts.save_csv(
        f"{file_label}_rows_without_keys.csv",
        rows_without_keys,
        f"{label} rows with every key blank; left out of the comparison",
    )
    reporter.journal.warning(
        f"{len(rows_without_keys):,} {label} row(s) have every key blank and were left out."
    )


def _drop_rows_without_keys(frame: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    """One key: drop rows where it is blank. Several keys: drop rows where all are."""
    present = [key for key in keys if key in frame.columns]
    if not present:
        return frame.copy()
    if len(present) == 1:
        return frame.dropna(subset=present)
    return frame.loc[frame[present].notna().any(axis=1)].copy()


def _format_datetime_columns(
    frame: pd.DataFrame, datetime_columns: tuple[str, ...]
) -> pd.DataFrame:
    result = frame.copy()
    for column in datetime_columns:
        if column not in result.columns:
            continue
        values = result[column]
        if pd.api.types.is_float_dtype(values) or pd.api.types.is_integer_dtype(values):
            parsed = pd.to_datetime(
                values, unit="D", origin="1899-12-30", errors="coerce"
            )
        else:
            parsed = pd.to_datetime(values, errors="coerce")
        result[column] = parsed.dt.strftime(DISPLAY_DATETIME_FORMAT).fillna("")
    return result


def _canonical_number_text(value: Any) -> Any:
    """One spelling for a cell in a mostly-numeric column (see module docstring)."""
    if pd.isna(value):
        return pd.NA
    if isinstance(value, (bool, np.bool_)):
        return "True" if bool(value) else "False"
    if isinstance(value, str):
        text = value.strip()
        if text == "":
            return pd.NA
        if text in _CANONICAL_TEXT:
            return _CANONICAL_TEXT[text]

    number = pd.to_numeric(value, errors="coerce")
    if pd.notna(number):
        number = float(number)
        if number == 0:
            return "0"
        if math.isfinite(number) and number.is_integer():
            return str(int(number))
    return str(value)


def _format_numeric_columns(
    frame: pd.DataFrame, numeric_columns: tuple[str, ...]
) -> pd.DataFrame:
    result = frame.copy()
    for column in numeric_columns:
        if column in result.columns:
            result[column] = result[column].map(_canonical_number_text)
    return result


def _blank_cells_to_na(frame: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    result = frame.copy()
    for column in result.columns:
        if column in keys:
            continue
        values = result[column]
        is_blank = values.isna() | values.astype("string").str.strip().eq("").fillna(
            False
        )
        result[column] = values.mask(is_blank, pd.NA)
    return result


def _normalize_whitespace(frame: pd.DataFrame) -> pd.DataFrame:
    """Collapse whitespace in text columns. Columns holding real booleans are skipped."""
    result = frame.copy()
    for column in result.columns:
        values = result[column]
        if not (pd.api.types.is_string_dtype(values) or values.dtype == "object"):
            continue
        if values.dropna().map(lambda v: v is True or v is False).any():
            continue
        result[column] = (
            values.astype("string").str.replace(r"\s+", " ", regex=True).str.strip()
        )
    return result


def _add_classic_gxp_columns(
    frame: pd.DataFrame, table: TableContext, reporter: Reporter
) -> pd.DataFrame:
    if table.table_type is not TableType.GXP:
        return frame
    missing = [c for c in table.columns.classic_gxp if c not in frame.columns]
    if not missing:
        reporter.journal.info("Classic GxP columns found.")
        return frame
    result = frame.copy()
    for column in missing:
        result[column] = None
    reporter.journal.info(f"Classic GxP columns added as blanks: {', '.join(missing)}")
    return result
