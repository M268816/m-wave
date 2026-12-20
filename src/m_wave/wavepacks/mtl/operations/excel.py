# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
Everything that drives Excel through xlwings lives in this one file.

Excel is used for ONE job only: writing the Append copy of the MTL. The MTL
is a controlled document full of text boxes and template elements that only
Excel itself saves faithfully. Every READ uses openpyxl instead (see
workbook.py): it is faster, needs no Excel, and never changes the file.

    with ExcelSession() as excel:
        workbook = excel.open_workbook(copy_path)
        table = excel.find_table(workbook, "MTL GxP-VAL", "Table2")
        table.update(values, index=False)
        excel.save(workbook)

Rules:
    * One hidden Excel instance per session, always closed at the end, even
      after an error. A failure while closing is logged but never hides the
      error that happened first.
    * Excel's COM errors are turned into ExcelError with a sentence a user
      can act on ("Excel stopped responding...").
    * xlwings is imported only when a session starts, so the rest of the pack
      (and the tests) work on machines without Excel.
"""

from __future__ import annotations

import time
from typing import Any, Self

from m_wave.core.debug_log import DebugLog

# Windows COM error codes seen in field reports.
RPC_SERVER_UNAVAILABLE = -2147023174  # 0x800706BA
RPC_CALL_FAILED = -2147023170  # 0x800706BE
EXCEL_BUSY = -2146777998  # 0x800AC472, "the application is busy"

SAVE_ATTEMPTS = 3
SECONDS_BETWEEN_SAVE_ATTEMPTS = 3.0


class ExcelError(RuntimeError):
    """Excel could not do what was asked. The message is written for the user."""


def describe_excel_error(error: BaseException) -> str:
    """Turn a COM error into one sentence a user can act on."""
    code = error.args[0] if error.args and isinstance(error.args[0], int) else None
    if code in (RPC_SERVER_UNAVAILABLE, RPC_CALL_FAILED):
        return (
            "Excel stopped responding (RPC error). Close every Excel window, "
            "check Task Manager for a leftover EXCEL.EXE, then try again."
        )
    if code == EXCEL_BUSY:
        return "Excel was busy and did not respond. Close any open dialogs in Excel."
    return f"Excel reported an error: {error}"


class ExcelSession:
    """A hidden Excel instance that is always closed when the ``with`` ends."""

    def __init__(self) -> None:
        self._app: Any = None
        self._workbooks: list[Any] = []
        self._debug = DebugLog()

    def __enter__(self) -> Self:
        try:
            import xlwings
        except ImportError as error:
            raise ExcelError(
                "xlwings is not installed, so Excel cannot be used."
            ) from error
        try:
            self._app = xlwings.App(visible=False, add_book=False)
            self._app.display_alerts = False
        except Exception as error:
            raise ExcelError(describe_excel_error(error)) from error
        return self

    def __exit__(self, *exc_info: object) -> None:
        for workbook in self._workbooks:
            try:
                workbook.close()
            except Exception as error:  # noqa: BLE001 - never hide the first error
                self._debug.error("Could not close a workbook", error=error)
        try:
            if self._app is not None:
                self._app.quit()
        except Exception as error:  # noqa: BLE001 - never hide the first error
            self._debug.error("Could not quit Excel", error=error)

    # ------------------------------------------------------------------
    def open_workbook(self, path: Any) -> Any:
        try:
            workbook = self._app.books.open(str(path))
        except Exception as error:
            raise ExcelError(
                f"Could not open {path}. {describe_excel_error(error)}"
            ) from error
        self._workbooks.append(workbook)
        return workbook

    @staticmethod
    def find_table(workbook: Any, worksheet_name: str, table_id: str) -> Any:
        try:
            sheet = workbook.sheets[worksheet_name]
        except Exception:  # noqa: BLE001 - xlwings raises a plain KeyError/COM error
            raise ExcelError(
                f"The workbook has no worksheet named {worksheet_name!r}."
            ) from None
        try:
            return sheet.tables[table_id]
        except Exception:  # noqa: BLE001
            raise ExcelError(
                f"Worksheet {worksheet_name!r} has no Excel table named {table_id!r}. "
                "Check the table name in mtl_config.json."
            ) from None

    def save(self, workbook: Any) -> None:
        """Save, retrying a few times while Excel says it is busy."""
        for attempt in range(1, SAVE_ATTEMPTS + 1):
            try:
                workbook.save()
                return
            except Exception as error:
                code = error.args[0] if error.args else None
                if code == EXCEL_BUSY and attempt < SAVE_ATTEMPTS:
                    self._debug.warning("Excel busy, retrying save (%s)", attempt)
                    time.sleep(SECONDS_BETWEEN_SAVE_ATTEMPTS)
                    continue
                raise ExcelError(describe_excel_error(error)) from error

    # ------------------------------------------------------------------
    # Filters (append only)
    # ------------------------------------------------------------------
    def table_is_filtered(self, table: Any) -> bool:
        """True when rows are hidden by a filter. Unknown counts as filtered."""
        try:
            auto_filter = table.api.AutoFilter
            if auto_filter is not None and auto_filter.FilterMode:
                return True
        except Exception as error:  # noqa: BLE001
            self._debug.error("Could not read the table AutoFilter", error=error)
        try:
            return bool(table.parent.api.FilterMode)
        except Exception as error:  # noqa: BLE001
            self._debug.error("Could not read the sheet FilterMode", error=error)
            return True

    def clear_filters(self, table: Any) -> None:
        try:
            if table.api.AutoFilter is not None and table.api.AutoFilter.FilterMode:
                table.api.AutoFilter.ShowAllData()
            if table.parent.api.FilterMode:
                table.parent.api.ShowAllData()
        except Exception as error:  # noqa: BLE001 - checked again by the caller
            self._debug.error("Clearing the filter failed", error=error)
