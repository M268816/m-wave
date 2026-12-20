# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
Reading the MTL's Excel TABLE straight from the .xlsx file, with openpyxl.
Excel is never started, and the file is only read, never saved.

    frame = read_table(path, "MTL GxP-VAL", "Table2")

Used for every read: Compare, the MTL that Append starts from, and Append's
read-back check of the copy that Excel wrote. WRITING the Append copy stays
with Excel (excel.py), because openpyxl cannot keep the MTL's text boxes and
template elements when it saves.

Things to know about reading a file instead of asking Excel:
    * Formula cells give the value Excel SAVED with the file (``data_only``).
      A file last saved by Excel always has those values.
    * A totals row, if the table has one, is not part of the data.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from openpyxl import load_workbook
from openpyxl.utils.cell import range_boundaries
from openpyxl.workbook.workbook import Workbook
from openpyxl.worksheet.table import Table
from openpyxl.worksheet.worksheet import Worksheet


class WorkbookError(RuntimeError):
    """The workbook could not be read. The message is for the user."""


# ----------------------------------------------------------------------
# Reading
# ----------------------------------------------------------------------
def read_table(path: Path, worksheet_name: str, table_id: str) -> pd.DataFrame:
    """The Excel table as a DataFrame: header row -> columns, blanks -> None."""
    workbook = _open(path)
    try:
        table = ExcelTable(*_find_table(workbook, worksheet_name, table_id))
        return table.to_frame()
    finally:
        workbook.close()


def _open(path: Path) -> Workbook:
    try:
        # data_only: the values Excel saved, not the formulas.
        return load_workbook(path, data_only=True)
    except PermissionError as error:
        raise WorkbookError(
            f"{Path(path).name} is locked. If it is open in Excel with unsaved "
            "changes, save and close it, then try again."
        ) from error
    except Exception as error:  # zipfile / XML errors: not a real .xlsx
        raise WorkbookError(
            f"Could not read {Path(path).name} as an Excel workbook: {error}"
        ) from error


def _find_table(
    workbook: Workbook, worksheet_name: str, table_id: str
) -> tuple[Worksheet, Table]:
    if worksheet_name not in workbook.sheetnames:
        raise WorkbookError(f"The workbook has no worksheet named {worksheet_name!r}.")
    sheet = workbook[worksheet_name]
    if table_id not in sheet.tables:
        raise WorkbookError(
            f"Worksheet {worksheet_name!r} has no Excel table named {table_id!r}. "
            f"Tables found: {', '.join(sheet.tables) or 'none'}. "
            "Check the table name in mtl_config.json."
        )
    return sheet, sheet.tables[table_id]


class ExcelTable:
    """One Excel table (ListObject) inside an open worksheet, for reading."""

    def __init__(self, sheet: Worksheet, table: Table) -> None:
        self.sheet = sheet
        self.table = table
        first_col, first_row, last_col, last_row = range_boundaries(str(table.ref))
        assert first_col and first_row and last_col and last_row
        self.first_col, self.header_row = first_col, first_row
        self.last_col = last_col
        self.last_row = last_row - (table.totalsRowCount or 0)  # data rows only

    @property
    def column_names(self) -> list[str]:
        return [
            "" if cell.value is None else str(cell.value)
            for cell in self.sheet[self.header_row][self.first_col - 1 : self.last_col]
        ]

    def to_frame(self) -> pd.DataFrame:
        rows = self.sheet.iter_rows(
            min_row=self.header_row + 1,
            max_row=self.last_row,
            min_col=self.first_col,
            max_col=self.last_col,
            values_only=True,
        )
        frame = pd.DataFrame(list(rows), columns=self.column_names)
        # A new Excel table always has one blank data row: that means "empty".
        if frame.isna().all(axis=None):
            return frame.iloc[0:0]
        return frame
