"""The starter pack's logic, run the same way the screen runs it."""

from m_wave.core.reporting.report_run import run_with_report
from m_wave.core.reporting.reporter import Reporter
from m_wave.core.reporting.status import RunStatus
from m_wave.wavepacks.csv_profile.logic import run_profile
from m_wave.wavepacks.csv_profile.models import ProfileRequest


def profile(tmp_path, text, key_column=""):
    csv_path = tmp_path / "input.csv"
    csv_path.write_text(text, encoding="utf-8")
    request = ProfileRequest(csv_path, key_column)
    captured = {}

    def build(reporter):
        captured["report"] = run_profile(reporter, request)
        return captured["report"]

    outcome = run_with_report(
        Reporter(), request.report_title, "CSV Profile", tmp_path, build
    )
    return outcome, captured["report"]


def test_clean_file_passes(tmp_path):
    outcome, report = profile(tmp_path, "Name,Value\nA,1\nB,2\n")
    assert outcome.status is RunStatus.PASS
    assert report.row_count == 2 and report.key_column == "Name"
    assert outcome.pdf_path is not None and outcome.pdf_path.exists()


def test_duplicates_and_blanks_fail_with_findings(tmp_path):
    outcome, report = profile(tmp_path, "Name,Value\nA,1\nA,2\n,3\n")
    assert outcome.status is RunStatus.FAIL
    assert report.duplicate_keys == 1 and report.blank_keys == 1
    assert {issue.check for issue in report.issues} == {"Unique keys", "Blank keys"}
    assert any(outcome.report_folder.rglob("duplicate_keys.csv"))


def test_unknown_key_column_is_a_clear_failure(tmp_path):
    outcome, report = profile(tmp_path, "Name\nA\n", key_column="Tag")
    assert outcome.status is RunStatus.FAIL
    assert "not in the file" in report.issues[0].detail
