"""The run boundary, journal and PDF, without a display."""

from dataclasses import dataclass

from reportlab.platypus import Paragraph

from m_wave.core.events import EventQueue, LogLineEvent
from m_wave.core.reporting.journal import Journal, format_journal_entry
from m_wave.core.reporting.pdf.builder import PDFReportTemplate
from m_wave.core.reporting.report_run import run_with_report
from m_wave.core.reporting.reporter import Reporter, safe_filename
from m_wave.core.reporting.status import RunStatus


@dataclass
class TinyReport(PDFReportTemplate):
    def build_components(self, text_styles, width):
        return [Paragraph("Body <with> & characters", text_styles.body)]


def test_a_finished_run_writes_journal_pdf_and_status(tmp_path):
    def build(reporter):
        reporter.journal.info("doing the work")
        reporter.artifacts.save_text("notes.txt", "hello", "A note")
        return TinyReport(status=RunStatus.FAIL)

    outcome = run_with_report(
        Reporter(), "Title / with: bad chars", "Sub", tmp_path, build
    )

    assert outcome.status is RunStatus.FAIL
    assert outcome.pdf_path is not None and outcome.pdf_path.stat().st_size > 1000
    journal = (outcome.report_folder / "journal.log").read_text(encoding="utf-8")
    assert "doing the work" in journal
    assert any(outcome.report_folder.rglob("notes.txt"))


def test_an_exception_becomes_an_errored_pdf(tmp_path):
    def build(reporter):
        raise ZeroDivisionError("division by zero")

    outcome = run_with_report(Reporter(), "Broken", "Sub", tmp_path, build)

    assert outcome.status is RunStatus.ERRORED
    assert "ZeroDivisionError" in outcome.error_text
    assert outcome.pdf_path is not None and outcome.pdf_path.exists()
    assert "ERRORED" in outcome.summary_text.upper()


def test_journal_lines_reach_the_screen_queue():
    queue = EventQueue()
    Journal(queue).info("hello")
    lines = [e for e in queue.take_waiting_events() if isinstance(e, LogLineEvent)]
    assert lines and "hello" in " ".join(lines[0].lines)


def test_journal_entry_formatting_options():
    queue = EventQueue()
    Journal(queue).warning("careful")
    entry = next(e for e in queue.take_waiting_events() if isinstance(e, LogLineEvent))
    plain = format_journal_entry(entry, show_time=False, show_level=False)
    detailed = format_journal_entry(entry, show_time=True, show_level=True)
    assert "careful" in plain and "careful" in detailed
    assert len(detailed) > len(plain)


def test_safe_filename_removes_characters_windows_rejects():
    name = safe_filename('a/b\\c:d*e?f"g<h>i|j')
    assert not set('/\\:*?"<>|') & set(name)
