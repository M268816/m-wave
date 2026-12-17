# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates. All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

# stdlib
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

# third party
import pandas as pd
import ttkbootstrap as tkb
from ttkbootstrap import ScrolledText

from m_wave.core.reporting.reporter import Reporter

# local core


class CheckSecurityOption(str, Enum):
    """
    Enum:
    Determines if the processor should check security strings.

    ``NONE``    = Default, Should cause errors for option not selected.
    ``YES``     = Process shall check security strings
    ``NO``      = Process shall not check security strings
    """

    NONE = "ERROR"
    YES = "check security strings"
    NO = "not check security strings"


class ProcessorTypeOption(str, Enum):
    """
    Enum:
    Determines the process type.

    ``NONE``        = Default, should cause errors for option not selected.
    ``DOWNLOAD``    = Process shall download the MTL/CMD from Mango.
    ``APPEND``      = Process shall append data to a copy of the MLT/CMD.
    ``COMPARE``     = Process shall compare data between the MTL/CMD and a PI Builder
                      input file.
    """

    NONE = "ERROR"
    COMPARE = "compare"
    APPEND = "append"
    DOWNLOAD = "download"


@dataclass
class UIRefs:
    """
    Data class that captures this extension's UI widgets as referneces for manipulation
    during processing.
    """

    progress_bar: tkb.Progressbar
    process_button: tkb.Button
    opt_process: tkb.StringVar
    text_box: ScrolledText
    mtl_version: tkb.StringVar
    mtl_path: tkb.StringVar
    pib_path: tkb.StringVar


@dataclass(frozen=True)
class ProcessorRequest:
    """
    Data class that captures a user request for the MTL process.
    """

    process_type: ProcessorTypeOption
    check_security: CheckSecurityOption
    filter: str
    mtl_worksheet_name: str
    mtl_file_path: Path
    pib_file_path: Path
    title: str | None = None
    expected_revision: str | None = None  # shown in GUI; used only as a check

    @property
    def report_name(self) -> str:
        return self.title or self.filter


def report_shape_differences(
    report: Reporter, mtl_df: pd.DataFrame, input_df: pd.DataFrame
) -> tuple:
    """
    Reports the dimensions of the input data frames and returns that info in a tuple by:
    (mtl_rows, input_rows, mtl_cols, input_cols)
    """
    mtl_rows = mtl_df.shape[0]
    mtl_cols = mtl_df.shape[1]

    input_rows = input_df.shape[0]
    input_cols = input_df.shape[1]

    comparison = {
        "shapes_equal": mtl_df.shape == input_df.shape,
        "mtl_rows": mtl_rows,
        "mtl_cols": mtl_cols,
        "input_rows": input_rows,
        "input_cols": input_cols,
        "row_difference": abs(mtl_rows - input_rows),
        "column_difference": abs(mtl_cols - input_cols),
    }

    def _emit(mtl_dim, input_dim, dimension):
        plural = f"{dimension}s"
        if mtl_dim == input_dim:
            report.journal.info(f"{dimension} counts match!")
        else:
            diff = abs(mtl_dim - input_dim)
            larger, smaller = (
                ("MTL", "PI Builder") if mtl_dim > input_dim else ("PI Builder", "MTL")
            )
            report.journal.warning(f"{larger} has {diff} more {plural} than {smaller}.")

    report.journal.info("Tables shape comparison:")
    for key, value in comparison.items():
        report.journal.info(f"{key:>19}:\t{value}")

    _emit(mtl_cols, input_cols, "column")
    _emit(mtl_rows, input_rows, "row")

    return (mtl_rows, input_rows, mtl_cols, input_cols)
