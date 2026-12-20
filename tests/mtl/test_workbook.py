"""
Reading the MTL's Excel table with openpyxl, on real .xlsx files made in a
temporary folder. No Excel needed. (Writing the Append copy uses Excel, which
the tests stand in for.)
"""

import datetime as dt

import pandas as pd
import pytest
from openpyxl import Workbook, load_workbook
from openpyxl.worksheet.table import Table

from m_wave.wavepacks.mtl.config import load_mtl_config
from m_wave.wavepacks.mtl.operations.append import AppendRun
from m_wave.wavepacks.mtl.operations.inputs import (
    normalize_datetime_columns,
    read_mtl_table,
)
from m_wave.wavepacks.mtl.operations.workbook import WorkbookError, read_table
from tests.mtl import sample_tables

SHEET, TABLE = "Tags", "TagTable"


def make_workbook(path, frame, sheet=SHEET, table_id=TABLE, start_row=3):
    """A workbook with a title, one Excel table, and a formula outside it."""
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = sheet
    worksheet["A1"] = "Master Tag List"
    worksheet["H1"] = "=1+1"  # a formula outside the table must survive
    columns = list(frame.columns)
    for index, name in enumerate(columns, start=1):
        worksheet.cell(start_row, index, name)
    rows = frame.astype(object).where(frame.notna(), None).values.tolist()
    for offset, row in enumerate(rows or [[None] * len(columns)], start=1):
        for index, value in enumerate(row, start=1):
            cell = worksheet.cell(start_row + offset, index, value)
            if isinstance(value, dt.datetime):
                cell.number_format = "dd-mmm-yyyy hh:mm"
    last_row = start_row + max(len(rows), 1)
    last_col = chr(ord("A") + len(columns) - 1)
    worksheet.add_table(
        Table(displayName=table_id, ref=f"A{start_row}:{last_col}{last_row}")
    )
    workbook.save(path)
    return path


def small_frame():
    return pd.DataFrame(
        {
            "Name": ["TAG.A", "TAG.B"],
            "Version": [3, 2],
            "zero": [1.5, None],
            "CreationDate": [dt.datetime(2024, 1, 1, 10, 0), None],
        }
    )


def test_read_table_returns_the_table_rows(tmp_path):
    path = make_workbook(tmp_path / "mtl.xlsx", small_frame())
    frame = read_table(path, SHEET, TABLE)
    assert list(frame.columns) == ["Name", "Version", "zero", "CreationDate"]
    assert frame["Name"].tolist() == ["TAG.A", "TAG.B"]
    assert frame.loc[0, "CreationDate"] == pd.Timestamp("2024-01-01 10:00")
    assert pd.isna(frame.loc[1, "zero"])


def test_a_new_table_with_one_blank_row_reads_as_empty(tmp_path):
    path = make_workbook(tmp_path / "mtl.xlsx", small_frame().iloc[0:0])
    assert read_table(path, SHEET, TABLE).empty


@pytest.mark.parametrize(
    ("sheet", "table_id", "message"),
    [("Nope", TABLE, "no worksheet named"), (SHEET, "Nope", "no Excel table named")],
)
def test_missing_sheet_or_table_is_explained(tmp_path, sheet, table_id, message):
    path = make_workbook(tmp_path / "mtl.xlsx", small_frame())
    with pytest.raises(WorkbookError, match=message):
        read_table(path, sheet, table_id)


def test_not_a_workbook_is_explained(tmp_path):
    path = tmp_path / "mtl.xlsx"
    path.write_text("not a zip file")
    with pytest.raises(WorkbookError, match="Could not read"):
        read_table(path, SHEET, TABLE)


def test_a_totals_row_is_not_read_as_data(tmp_path):
    path = make_workbook(tmp_path / "mtl.xlsx", small_frame())
    workbook = load_workbook(path)
    sheet = workbook[SHEET]
    sheet["A6"] = "Total"
    sheet.tables[TABLE].ref = "A3:D6"
    sheet.tables[TABLE].totalsRowCount = 1
    workbook.save(path)
    assert read_table(path, SHEET, TABLE)["Name"].tolist() == ["TAG.A", "TAG.B"]


def write_like_excel(self, workbook_path, planned):
    """Test stand-in for the Excel write: put the planned rows in the table."""
    worksheet = self.table.worksheet
    workbook = load_workbook(workbook_path)
    sheet = workbook[worksheet.name]
    table = sheet.tables[worksheet.table_id]
    header_row = int(table.ref.split(":")[0][1:])
    rows = planned.astype(object).where(planned.notna(), None).values.tolist()
    for offset, row in enumerate(rows, start=1):
        for index, value in enumerate(row, start=1):
            if isinstance(value, pd.Timestamp):
                value = value.to_pydatetime()
            # .value = ..., because cell(r, c, None) leaves the old value
            sheet.cell(header_row + offset, index).value = value
    last_col = table.ref.split(":")[1].rstrip("0123456789")
    table.ref = f"A{header_row}:{last_col}{header_row + len(rows)}"
    workbook.save(workbook_path)


def test_full_append_reads_and_verifies_real_files(tmp_path, reporter, monkeypatch):
    """openpyxl read -> plan -> (stand-in for the Excel write) -> openpyxl read-back."""
    monkeypatch.setattr(AppendRun, "_write_table", write_like_excel)
    config = load_mtl_config()
    table = config.table_context("MTL GxP-VAL")
    mtl, pi_builder = sample_tables.gxp_frames()
    # read_pi_builder_csv turns date text into dates; do the same here.
    pi_builder = normalize_datetime_columns(pi_builder, table.columns.datetime)
    mtl_path = make_workbook(
        tmp_path / "mtl.xlsx", mtl, table.worksheet.name, table.worksheet.table_id
    )
    run = AppendRun(
        table,
        "20701076",
        reporter,
        read_mtl_table=read_mtl_table,
        read_csv=lambda path, table, reporter: pi_builder,
    )
    outcome = run.run(mtl_path, tmp_path / "pi.csv", source_revision="3")

    assert outcome.written and outcome.verified
    assert outcome.output_path is not None
    assert outcome.output_path.name == "20701076_v4_appended.xlsx"
    appended = read_mtl_table(outcome.output_path, table)
    assert len(appended) == len(mtl) + 1
    assert "TAG.E" in appended["Name"].tolist()
    assert len(read_mtl_table(mtl_path, table)) == len(mtl)  # original untouched
