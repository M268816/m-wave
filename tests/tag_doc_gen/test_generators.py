from pathlib import Path

import pandas as pd
import pytest

from m_wave.wavepacks.tag_doc_gen.config import TDGConfigError, load_config
from m_wave.wavepacks.tag_doc_gen.models import DocumentKind, TagFileType, TagSettings
from m_wave.wavepacks.tag_doc_gen.operations import generators

FIXTURES = Path(__file__).parents[1] / "fixtures"
SETTINGS = TagSettings("PL12", "ED044", "DRTSTDC", "EXP")


@pytest.fixture(scope="module")
def config():
    return load_config()


def _rows(name: str) -> list[dict]:
    frame = pd.read_csv(FIXTURES / name, dtype=str, keep_default_na=False)
    return frame.to_dict("records")


def test_filter_file(config):
    out = generators.filter_file(_rows("kepware_tags.csv"), SETTINGS, config)
    assert list(out.columns) == config.filter_file_headers
    assert out.loc[0, "NodeId"] == "ns=2;s=ED044.DRTSTDC.TT101_PV"
    assert out.loc[0, "CustomStreamId"] == "USJA_EXP_PL12_TT101_PV"
    assert out["SamplingInterval"].isna().all()


def test_pi_attributes(config):
    out = generators.pi_attributes(_rows("kepware_tags.csv"), SETTINGS, config)
    assert out.loc[1].to_dict() == {
        "Prefix": "USJA_EXP_PL12_",
        "Tags": "USJA_EXP_PL12_PT102_PV",
        "Attributes": "PT102_PV",
        "Config String": r"\\%Server%\%@Tag Prefix%PT102_PV",
    }


def test_pi_tags_converts_types_and_sorts_by_instrument_tag(config):
    out = generators.pi_tags(_rows("kepware_tags.csv"), SETTINGS, config)
    assert list(out.columns) == config.kepware_to_pi_headers
    assert list(out["instrumenttag"]) == sorted(out["instrumenttag"])
    by_name = out.set_index("Name")
    assert by_name.loc["USJA_EXP_PL12_TT101_PV", "pointtype"] == "Float32"
    assert by_name.loc["USJA_EXP_PL12_XV103_CMD", "pointtype"] == "Digital"
    # Built from the Kepware Address, as in the original code.
    assert (
        by_name.loc["USJA_EXP_PL12_TT101_PV", "instrumenttag"] == "ED044.DRTSTDC.40001"
    )


def test_kepware_tags_from_pi(config):
    out = generators.kepware_tags(_rows("pi_tags.csv"), SETTINGS, config)
    assert list(out.columns) == config.kepware_export_headers
    first = out.iloc[0]
    assert first["Tag Name"] == "USJA_EXP_PL12_TT101_PV"
    assert first["Data Type"] == "FLOAT"
    assert first["Scan Rate"] == 100


def test_validation_reports_every_problem_up_front(config):
    frame = pd.DataFrame(
        {
            "Tag Name": ["A", "A", ""],
            "Address": ["1", "2", "3"],
            "Data Type": ["Float", "Weird", "Long"],
        }
    )
    issues = generators.validate_input(
        frame, TagFileType.KEPWARE_TAGS, [DocumentKind.PI_TAGS], config
    )
    assert [i.check for i in issues] == [
        "Blank tag names",
        "Duplicate tag names",
        "Unknown data types",
    ]
    assert "WEIRD" in issues[2].detail


def test_validation_catches_the_wrong_file_type(config):
    frame = pd.read_csv(FIXTURES / "pi_tags.csv", dtype=str)
    issues = generators.validate_input(
        frame, TagFileType.KEPWARE_TAGS, [DocumentKind.FILTER_FILE], config
    )
    assert issues[0].check == "Missing columns"


def test_config_missing_key_fails_at_load(tmp_path):
    bad = tmp_path / "tdg.json"
    bad.write_text('{"FILTER_FILE_HEADERS": []}', encoding="utf-8")
    with pytest.raises(TDGConfigError, match="missing"):
        load_config(bad)
