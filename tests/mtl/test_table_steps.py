"""Formatting, filtering, sorting and security strings: pure pandas, no Excel."""

import pytest

from m_wave.core.reporting.reporter import Reporter
from m_wave.wavepacks.mtl.config import load_mtl_config
from m_wave.wavepacks.mtl.operations.filtering import filter_rows, mask_to_regex
from m_wave.wavepacks.mtl.operations.formatting import conform_columns, format_table
from m_wave.wavepacks.mtl.operations.security import SecurityStringChecker
from m_wave.wavepacks.mtl.operations.sorting import sort_table
from tests.mtl import sample_tables


@pytest.fixture(scope="module")
def config():
    return load_mtl_config()


def test_every_worksheet_in_the_config_has_a_table_context(config):
    for name in config.worksheet_names:
        table = config.table_context(name)
        assert table.rules.index_keys, name


def test_conform_columns_handles_tables_with_different_columns(config, reporter):
    # Regression: the old code raised "Can only compare identically-labeled
    # Series" here, so GxP comparisons ended ERRORED.
    table = config.table_context("MTL GxP-VAL")
    mtl, pi_builder = sample_tables.gxp_frames()
    mtl = format_table(mtl, table, reporter, "MTL")
    pi_builder = format_table(pi_builder, table, reporter, "PI Builder")
    mtl, pi_builder = conform_columns(mtl, pi_builder, table, reporter)
    assert list(mtl.columns) == list(pi_builder.columns)
    assert "Asset Details" not in pi_builder.columns  # PI-only columns are not compared


def test_formatting_trims_key_whitespace(config, reporter):
    table = config.table_context("MTL GxP-VAL")
    mtl, _ = sample_tables.gxp_frames()
    formatted = format_table(mtl, table, reporter, "MTL")
    assert "TAG.D" in set(formatted["Name"])
    # With two key columns a row is only set aside when BOTH are blank; this
    # row still has its ObjectType, so it stays (with a blank Name).
    assert len(formatted) == 5 and formatted["Name"].isna().sum() == 1


@pytest.mark.parametrize(
    ("mask", "text", "matches"),
    [
        ("*TIC*", "01-TIC-101", True),
        ("TAG.A", "TAG.A", True),
        ("TAG.A", "TAGXA", False),  # "." is literal, not "any character"
        ("Tpl*", "XTplA", False),
    ],
)
def test_filter_masks_match_like_pi_builder(mask, text, matches):
    import re

    assert bool(re.match(mask_to_regex(mask), text, flags=re.IGNORECASE)) is matches


def test_filter_rows_on_the_configured_columns(config):
    table = config.table_context("MTL GxP-VAL")
    mtl, _ = sample_tables.gxp_frames()
    assert list(filter_rows(mtl, "TAG.A", table)["Name"]) == ["TAG.A"]
    assert len(filter_rows(mtl, "", table)) == len(mtl)


def test_element_templates_sort_parents_before_children(config):
    table = config.table_context("CMD-Element Templates-VAL")
    mtl, _ = sample_tables.element_template_frames()
    order = list(sort_table(mtl, table)["Name"])
    assert order == [
        "TplA",
        "Attr1",
        "An1",
        "Rule1",
        "Notif1",
        "Fmt1",
        "Prop1",
        "TplB",
        "Attr2",
        "Ext",
    ]


def test_security_strings_compare_by_meaning_not_text(config):
    checker = SecurityStringChecker(config.table_context("MTL GxP-VAL"), Reporter())
    result = checker.compare(
        "TAG.A",
        "ptsecurity",
        "piadmins: A(r,w) | PI_View: A(r)",
        "PI_View:A(r)|piadmins:A(w, r)",  # same rights, different order and spacing
    )
    assert result is not None and result.mtl_matches_pi


def test_security_string_difference_is_found(config):
    checker = SecurityStringChecker(config.table_context("MTL GxP-VAL"), Reporter())
    result = checker.compare(
        "TAG.C", "ptsecurity", "piadmins: A(r)", "piadmins: A(r,w)"
    )
    assert result is not None and not result.mtl_matches_pi
    assert not checker.comparison_table([result]).empty


def test_unreadable_security_string_is_reported_not_raised(config):
    checker = SecurityStringChecker(
        config.table_context("CMD-Element Templates-VAL"), Reporter()
    )
    assert (
        checker.compare(
            "x", "securitystring", "Administrators: A(w)", "Administrators: A(w,bogus)"
        )
        is None
    )
    assert checker.issues
