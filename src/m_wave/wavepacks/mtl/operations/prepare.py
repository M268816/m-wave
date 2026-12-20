# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
prepare_tables: the one pipeline that turns the two raw inputs into tables
ready to compare. Each step is journaled, and before/after snapshots are saved
as artifacts so a reviewer can follow every change.

    raw MTL + raw CSV
      -> snapshot "before"
      -> format (canonical text in every cell)
      -> conform columns (the MTL defines the columns)
      -> filter (only if the user entered one)
      -> sort (MTL document order)
      -> snapshot "after"
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from m_wave.core.reporting.issues import RunStopped
from m_wave.core.reporting.reporter import Reporter
from m_wave.wavepacks.mtl.config import TableContext
from m_wave.wavepacks.mtl.operations.filtering import filter_rows
from m_wave.wavepacks.mtl.operations.formatting import conform_columns, format_table
from m_wave.wavepacks.mtl.operations.sorting import sort_table


@dataclass(frozen=True)
class PreparedTables:
    mtl: pd.DataFrame
    pi_builder: pd.DataFrame


def prepare_tables(
    mtl_raw: pd.DataFrame,
    pi_builder_raw: pd.DataFrame,
    table: TableContext,
    reporter: Reporter,
    filter_text: str = "",
) -> PreparedTables:
    journal = reporter.journal
    artifacts = reporter.artifacts

    artifacts.save_csv("mtl_before_formatting.csv", mtl_raw, "The MTL table as read")
    artifacts.save_csv(
        "pi_builder_before_formatting.csv", pi_builder_raw, "The PI Builder CSV as read"
    )

    journal.heading("Formatting the MTL table")
    mtl = format_table(mtl_raw, table, reporter, "MTL")
    journal.heading("Formatting the PI Builder table")
    pi_builder = format_table(pi_builder_raw, table, reporter, "PI Builder")

    journal.heading("Conforming columns")
    journal.info("The MTL is the source of truth for which columns are compared.")
    mtl, pi_builder = conform_columns(mtl, pi_builder, table, reporter)

    if filter_text.strip():
        journal.heading(f"Filtering with: {filter_text}")
        mtl = filter_rows(mtl, filter_text, table)
        pi_builder = filter_rows(pi_builder, filter_text, table)
        journal.info(f"Rows kept: MTL {len(mtl):,}, PI Builder {len(pi_builder):,}")
        for label, frame in (("MTL", mtl), ("PI Builder", pi_builder)):
            if frame.empty:
                raise RunStopped(
                    "Filtering",
                    f'The filter "{filter_text}" matched no {label} rows. Check the '
                    "filter, or export the PI Builder CSV again with a matching PI filter.",
                )
    else:
        journal.info("No filter: every row is compared.")

    journal.heading("Sorting both tables into MTL order")
    mtl = sort_table(mtl, table)
    pi_builder = sort_table(pi_builder, table)

    artifacts.save_csv("mtl_after_formatting.csv", mtl, "The MTL table as compared")
    artifacts.save_csv(
        "pi_builder_after_formatting.csv", pi_builder, "The PI Builder CSV as compared"
    )
    return PreparedTables(mtl, pi_builder)
