"""
Shared test helpers. Nothing here needs a display, Excel or Windows.

The ``reporter`` fixture gives a headless Reporter with a report already
started in a temporary folder, which is how every WavePack's logic runs.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from m_wave.core.reporting.pdf.error_report import ErrorReport
from m_wave.core.reporting.reporter import Reporter

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def reporter(tmp_path: Path) -> Iterator[Reporter]:
    reporter = Reporter()
    reporter.start_report("test run", "pytest", tmp_path)
    yield reporter
    if reporter.report is not None:  # the test did not finish it itself
        reporter.finish_report(ErrorReport(error_text="test ended"))
