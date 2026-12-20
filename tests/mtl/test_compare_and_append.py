"""TableComparison and plan_append on the sample tables."""

import pandas as pd
import pytest

from m_wave.core.reporting.issues import RunStopped
from m_wave.core.reporting.status import RunStatus
from m_wave.wavepacks.mtl.config import load_mtl_config
from m_wave.wavepacks.mtl.operations.append import AppendRun, plan_append, same_value
from m_wave.wavepacks.mtl.operations.compare import TableComparison
from m_wave.wavepacks.mtl.operations.prepare import prepare_tables
from tests.mtl import sample_tables


@pytest.fixture(scope="module")
def config():
    return load_mtl_config()


def compare(config, reporter, worksheet, check_security=True):
    table = config.table_context(worksheet)
    mtl, pi_builder = sample_tables.CASES[worksheet]()
    prepared = prepare_tables(mtl, pi_builder, table, reporter)
    return TableComparison(table, reporter).run(
        prepared.mtl, prepared.pi_builder, check_security
    )


def test_matching_tables_pass(config, reporter):
    result = compare(config, reporter, "CMD-Elements-Build")
    assert result.status is RunStatus.PASS
    assert result.records_compared == 5 and result.records_differing == 0


def test_one_changed_value_fails_with_the_cell_listed(config, reporter):
    result = compare(config, reporter, "MTL-Digital Sets-VAL&PROD")
    assert result.status is RunStatus.FAIL
    assert result.records_differing == 1
    assert [d.column.lower() for d in result.differences] == ["enumerationvalue"]
    assert result.differences_csv is not None and result.differences_csv.exists()


def test_security_failures_are_counted(config, reporter):
    result = compare(config, reporter, "CMD-Element Templates-VAL")
    assert result.status is RunStatus.FAIL
    assert result.security.mtl_pi_mismatches == 1
    assert result.security.records_checked == 10


def test_security_can_be_switched_off(config, reporter):
    result = compare(
        config, reporter, "CMD-Element Templates-VAL", check_security=False
    )
    assert not result.security.performed
    assert result.security.mtl_pi_mismatches == 0


def test_gxp_comparison_now_finishes(config, reporter):
    result = compare(config, reporter, "MTL GxP-VAL")
    assert result.status is RunStatus.FAIL  # was ERRORED before the conform fix
    assert result.only_in_mtl == 2 and result.only_in_pi == 1


def test_filter_that_matches_nothing_stops_the_run(config, reporter):
    table = config.table_context("MTL GxP-VAL")
    mtl, pi_builder = sample_tables.gxp_frames()
    with pytest.raises(RunStopped):
        prepare_tables(mtl, pi_builder, table, reporter, filter_text="NO_SUCH_TAG*")


@pytest.mark.parametrize(
    ("a", "b", "same"),
    [("1", 1.0, True), ("TRUE", True, True), (None, "", True), ("a", "b", False)],
)
def test_same_value_ignores_type_noise(a, b, same):
    assert same_value(a, b) is same


def test_plan_append_inserts_updates_and_versions(config, reporter):
    table = config.table_context("MTL GxP-VAL")
    mtl, pi_builder = sample_tables.gxp_frames()
    plan = plan_append(mtl, pi_builder, 4, table, reporter)
    assert plan.inserted_keys == ["TAG.E | PIPoint"]
    assert plan.updated_keys == [
        "TAG.A | PIPoint",
        "TAG.B | PIPoint",
        "TAG.C | PIPoint",
    ]
    assert len(plan.table) == len(mtl) + 1
    new_row = plan.table[plan.table["Name"] == "TAG.E"].iloc[0]
    assert new_row["Version"] == 4
    untouched = plan.table[plan.table["Name"] == " TAG.D "].iloc[0]
    assert (
        untouched["Version"] == 1.0
    )  # rows the CSV does not mention keep their version


def test_append_with_nothing_new_writes_nothing(config, reporter):
    table = config.table_context("CMD-Elements-Build")
    mtl, pi_builder = sample_tables.element_frames()
    run = AppendRun(
        table,
        "12345",
        reporter,
        read_mtl_table=lambda path, table: mtl,
        read_csv=lambda path, table, reporter: pi_builder,
    )
    outcome = run.run(Path_("mtl.xlsx"), Path_("pi.csv"), source_revision="7")
    assert outcome.new_version == "8"
    assert not outcome.written and len(outcome.unchanged_keys) == 5


def test_append_refuses_a_revision_that_is_not_a_whole_number(config, reporter):
    table = config.table_context("CMD-Elements-Build")
    mtl, pi_builder = sample_tables.element_frames()
    run = AppendRun(table, "1", reporter, lambda p, t: mtl, lambda p, t, r: pi_builder)
    with pytest.raises(RunStopped, match="whole number"):
        run.run(Path_("mtl.xlsx"), Path_("pi.csv"), source_revision="3.10")


def test_append_stops_on_duplicate_keys_in_the_csv(config, reporter):
    table = config.table_context("CMD-Elements-Build")
    mtl, pi_builder = sample_tables.element_frames()
    doubled = pd.concat([pi_builder, pi_builder.iloc[[0]]], ignore_index=True)
    run = AppendRun(table, "1", reporter, lambda p, t: mtl, lambda p, t, r: doubled)
    with pytest.raises(RunStopped):
        run.run(Path_("mtl.xlsx"), Path_("pi.csv"), source_revision="3")


def Path_(name):
    from pathlib import Path

    return Path(name)
