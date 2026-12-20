"""End-to-end TDG runs with a headless Reporter: the same code path the screen uses."""

import pandas as pd
import pytest

from m_wave.core.reporting.report_run import run_with_report
from m_wave.core.reporting.reporter import Reporter
from m_wave.core.reporting.status import RunStatus
from m_wave.wavepacks.tag_doc_gen.config import load_config
from m_wave.wavepacks.tag_doc_gen.logic import run_tag_docs
from m_wave.wavepacks.tag_doc_gen.models import (
    DocGeneratorType,
    TagDocRequest,
    TagFileType,
    TagSettings,
)
from tests.conftest import FIXTURES

SETTINGS = TagSettings("PL12", "ED044", "DRTSTDC", "EXP")


def _run(tmp_path, request):
    reporter = Reporter()
    captured = {}

    def build(reporter):
        captured["template"] = run_tag_docs(reporter, request, load_config())
        captured["report"] = reporter.current_report
        return captured["template"]

    outcome = run_with_report(reporter, request.title, "test", tmp_path, build)
    return captured["report"], captured["template"], outcome


@pytest.mark.parametrize(
    ("file_type", "fixture", "expected_files"),
    [
        (
            TagFileType.KEPWARE_TAGS,
            "kepware_tags.csv",
            ["Filter_File", "PI_Attributes", "Instrument_Tags", "Pi_Tags"],
        ),
        (
            TagFileType.PI_TAGS,
            "pi_tags.csv",
            ["Kepware_Tags", "Filter_File", "PI_Attributes", "Instrument_Tags"],
        ),
    ],
)
def test_generate_all(tmp_path, file_type, fixture, expected_files):
    request = TagDocRequest(
        FIXTURES / fixture, file_type, DocGeneratorType.ALL, SETTINGS
    )
    report, template, outcome = _run(tmp_path, request)

    assert outcome.status is RunStatus.PASS
    assert [d.kind.value for d in template.outcome.documents] == expected_files
    for document in template.outcome.documents:
        assert not document.path.read_bytes().startswith(b"\xef\xbb\xbf")  # no BOM
        assert len(pd.read_csv(document.path)) == document.rows
    original = report.artifacts_folder / "DRTSTDC-Original.csv"
    assert original.read_bytes() == (FIXTURES / fixture).read_bytes()
    assert outcome.pdf_path is not None and outcome.pdf_path.exists()


def test_bad_input_fails_with_reasons_and_writes_nothing(tmp_path):
    request = TagDocRequest(
        FIXTURES / "pi_tags.csv",  # wrong file for the chosen type
        TagFileType.KEPWARE_TAGS,
        DocGeneratorType.KEPWARE_TO_FILTER,
        TagSettings("", "ED044", "DRTSTDC", "EXP"),
    )
    report, template, outcome = _run(tmp_path, request)

    assert outcome.status is RunStatus.FAIL
    assert template.outcome.documents == []
    checks = {issue.check for issue in template.outcome.issues}
    assert {"Missing setting", "Missing columns"} <= checks
    assert "NOTHING WAS GENERATED" in report.journal_path.read_text(encoding="utf-8")
    assert outcome.pdf_path is not None
