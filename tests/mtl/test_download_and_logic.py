"""The ManGo download (with a fake browser) and a full compare run (with a fake Excel)."""

from pathlib import Path

import pytest

from m_wave.core.reporting.issues import RunStopped
from m_wave.core.reporting.report_run import run_with_report
from m_wave.core.reporting.reporter import Reporter
from m_wave.core.reporting.status import RunStatus
from m_wave.wavepacks.mtl import logic
from m_wave.wavepacks.mtl.models import MtlRequest, Operation
from m_wave.wavepacks.mtl.operations.download import MtlDownloader, pick_new_file
from tests.mtl import sample_tables


def test_pick_new_file_prefers_the_document_number():
    before = {"old.xlsx": 10}
    after = {"old.xlsx": 10, "big.xlsx": 999, "20471406.xlsx": 50}
    assert pick_new_file(before, after, "20471406") == "20471406.xlsx"
    assert pick_new_file(before, before, "20471406") is None


def test_download_moves_the_new_workbook_into_stored_documents(tmp_path, reporter):
    downloads = tmp_path / "Downloads"
    downloads.mkdir()
    stored = tmp_path / "stored"

    def fake_browser(url):  # the "browser" saves the file straight away
        (downloads / "20471406 MTL.xlsx").write_bytes(b"workbook")

    downloader = MtlDownloader(
        reporter,
        "https://example.invalid/mtl",
        "20471406",
        stored,
        open_url=fake_browser,
        sleep=lambda seconds: None,
        timeout_seconds=5,
    )
    stored.mkdir()
    (stored / "20471406.xlsx").write_bytes(b"last month's import")
    downloaded = downloader.download(download_folder=downloads)
    assert downloaded.stored_path == stored / "20471406.xlsx"
    assert downloaded.stored_path.read_bytes() == b"workbook"


def test_download_times_out_with_a_clear_reason(tmp_path, reporter):
    downloader = MtlDownloader(
        reporter,
        "https://example.invalid/mtl",
        "1",
        tmp_path / "stored",
        open_url=lambda url: None,
        sleep=lambda seconds: None,
        timeout_seconds=3,
    )
    with pytest.raises(RunStopped, match="No new Excel file"):
        downloader.download(download_folder=tmp_path)


def test_full_compare_run_writes_a_pdf(tmp_path, monkeypatch):
    mtl, pi_builder = sample_tables.digital_frames()
    csv_path = tmp_path / "pi_builder.csv"
    pi_builder.to_csv(csv_path, index=False)
    mtl_path = tmp_path / "mtl.xlsx"
    mtl_path.write_bytes(b"not opened: the Excel reader is replaced below")
    monkeypatch.setattr(logic, "read_mtl_table", lambda path, table: mtl)

    request = MtlRequest(
        Operation.COMPARE,
        "MTL-Digital Sets-VAL&PROD",
        mtl_path,
        csv_path,
        check_security=True,
    )
    outcome = run_with_report(
        Reporter(),
        request.report_title,
        request.operation.subtitle,
        tmp_path,
        lambda reporter: logic.run_compare(reporter, request),
    )
    assert outcome.status is RunStatus.FAIL
    assert outcome.pdf_path is not None and outcome.pdf_path.exists()
    journal = (outcome.report_folder / "journal.log").read_text(encoding="utf-8")
    assert "Config SHA-256" in journal


def test_missing_file_stops_the_compare_cleanly(tmp_path):
    request = MtlRequest(
        Operation.COMPARE,
        "MTL GxP-VAL",
        tmp_path / "missing.xlsx",
        tmp_path / "missing.csv",
    )
    outcome = run_with_report(
        Reporter(),
        "t",
        "s",
        tmp_path,
        lambda reporter: logic.run_compare(reporter, request),
    )
    assert outcome.status is RunStatus.ERRORED
    assert outcome.error_text is None  # a handled stop, not a crash
    assert outcome.pdf_path is not None


def test_append_revision_must_match_the_screen(tmp_path, monkeypatch):
    monkeypatch.setattr(logic, "read_last_revision", lambda path: "12")
    request = MtlRequest(
        Operation.APPEND,
        "MTL GxP-VAL",
        Path("x.xlsx"),
        Path("y.csv"),
        expected_revision="11",
    )
    with pytest.raises(RunStopped, match="does not match"):
        logic.read_checked_revision(request)
