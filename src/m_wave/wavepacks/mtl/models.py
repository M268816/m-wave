# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
Plain data for the MTL WavePack: what the user asked for, and where the
pack's files are. No tkinter, no pandas.

The view builds an ``MtlRequest`` from widget VALUES on the UI thread and
hands the frozen request to the logic on the worker thread.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from m_wave.core.paths import APP_PATHS

# Bundled, read-only
INSTRUCTIONS_PATH = APP_PATHS.instructions_dir / "mtl_instructions.txt"
# Shipped next to the exe (too big to bundle inside it)
DEMO_VIDEO_PATH = APP_PATHS.extras_dir / "mtl_process_demo.mp4"
# Writable: where Import (download) puts the MTL workbook. Same folder as
# earlier versions, so an already-imported MTL is still found at startup.
STORED_DOCUMENTS_DIR = (
    APP_PATHS.user_config_dir / "mtl-cmd_processor" / "stored_documents"
)


def stored_mtl_path(document_number: str) -> Path:
    """Where the imported MTL is kept: <stored documents>/<document number>.xlsx"""
    return STORED_DOCUMENTS_DIR / f"{document_number}.xlsx"


class Operation(str, Enum):
    COMPARE = "compare"  # compare a PI Builder CSV with an MTL table
    APPEND = "append"  # insert/update CSV records into a COPY of the MTL
    DOWNLOAD = "download"  # import the current effective MTL from ManGo

    @property
    def subtitle(self) -> str:
        return {
            Operation.COMPARE: "MTL/CMD comparison",
            Operation.APPEND: "MTL/CMD append (update and insert)",
            Operation.DOWNLOAD: "MTL/CMD import from ManGo",
        }[self]


@dataclass(frozen=True)
class MtlRequest:
    operation: Operation
    worksheet_name: str
    mtl_path: Path | None
    pi_builder_path: Path | None
    filter_text: str = ""  # PI Builder style mask, e.g. "*TIC-101*"; compare only
    check_security: bool = True  # compare security strings (compare only)
    expected_revision: str | None = None  # the revision shown on screen, a cross-check

    @property
    def report_title(self) -> str:
        if self.operation is Operation.DOWNLOAD:
            return "MTL_CMD ManGo Download"
        parts = [self.operation.value.capitalize(), self.worksheet_name]
        if self.filter_text and self.operation is Operation.COMPARE:
            parts.append(self.filter_text)
        return " ".join(parts)
