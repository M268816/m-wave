from m_wave.wavepacks.tag_doc_gen.models import TagSettings
from m_wave.wavepacks.tag_doc_gen.operations import naming

SETTINGS = TagSettings(
    equipment_code="PL12",
    kepware_channel="ED044",
    kepware_device="DRTSTDC",
    department_code="EXP",
)


def test_tag_prefix():
    assert naming.tag_prefix(SETTINGS) == "USJA_EXP_PL12_"


def test_node_and_stream_ids():
    assert naming.node_id(SETTINGS, "TT101") == "ns=2;s=ED044.DRTSTDC.TT101"
    assert naming.stream_id(SETTINGS, "TT101") == "USJA_EXP_PL12_TT101"


def test_instrument_tag_matches_old_slice_for_default_prefix():
    node = naming.node_id(SETTINGS, "TT101")
    assert naming.instrument_tag(SETTINGS, "TT101") == node[7:]


def test_instrument_tag_follows_a_changed_prefix():
    """node_id[7:] silently broke when the prefix was not 7 characters."""
    custom = TagSettings("PL12", "ED044", "DRTSTDC", "EXP", node_id_prefix="ns=12;s=")
    assert naming.instrument_tag(custom, "TT101") == "ED044.DRTSTDC.TT101"


def test_config_string():
    assert naming.config_string("TT101") == r"\\%Server%\%@Tag Prefix%TT101"


def test_settings_problems():
    bad = TagSettings("", "ED044", " DRTSTDC", "EXP")
    titles = [issue.check for issue in bad.problems()]
    assert titles == ["Missing setting", "Setting has spaces"]
    assert SETTINGS.problems() == []
