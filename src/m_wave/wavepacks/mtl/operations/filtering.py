# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
The compare filter, written the same way as an AVEVA PI Builder search mask.

    *TIC*     contains "TIC"
    *TIC      ends with "TIC"
    TIC*      starts with "TIC"
    *A*B*     "A" somewhere before "B"
    TIC-101   exactly "TIC-101"

Matching ignores upper/lower case and checks every configured filter column
(``filter_keys`` in mtl_config.json). A row is kept if ANY of them matches.
"""

from __future__ import annotations

import re

import pandas as pd

from m_wave.wavepacks.mtl.config import TableContext


def mask_to_regex(mask: str) -> str:
    """'*TIC*' -> '^.*TIC.*$'. Everything except '*' is matched literally."""
    escaped = "".join(
        ".*" if character == "*" else re.escape(character) for character in mask.strip()
    )
    return f"^{escaped}$"


def filter_rows(frame: pd.DataFrame, mask: str, table: TableContext) -> pd.DataFrame:
    """Rows where any filter column matches ``mask``. No mask = every row."""
    if not mask.strip():
        return frame.copy()
    columns = [key for key in table.rules.filter_keys if key in frame.columns]
    if not columns:
        return frame.copy()

    pattern = mask_to_regex(mask)
    keep = pd.Series(False, index=frame.index)
    for column in columns:
        keep |= frame[column].astype("string").str.match(pattern, case=False, na=False)
    return frame.loc[keep].copy()
