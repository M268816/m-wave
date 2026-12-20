# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""Small text helpers for PDF tables. An em dash stands in for "no value"."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from m_wave.core.app_info import display_datetime

NO_VALUE = "\u2014"


def thousands(value: float | None) -> str:
    """1234 -> '1,234'."""
    return NO_VALUE if value is None else f"{value:,.0f}"


def percentage(value: float | None, decimals: int = 1) -> str:
    """99.96 -> '99.96%'."""
    return NO_VALUE if value is None else f"{value:.{decimals}f}%"


def format_datetime(moment: datetime | None) -> str:
    return NO_VALUE if moment is None else display_datetime(moment)


def shorten_path(path: Path | None, max_length: int = 128) -> str:
    """Keep the end of a long path (the file name is the useful part)."""
    if path is None:
        return NO_VALUE
    text = str(path)
    return text if len(text) <= max_length else "\u2026" + text[-(max_length - 1) :]
