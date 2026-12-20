# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
MTL WavePack: compare a PI Builder export with the MTL/CMD, append PI Builder
records to a verified copy of the MTL, or import the current MTL from ManGo.

Read the files in this order:

    models.py      plain data: the operations and the request (no Tk)
    config.py      the rules from mtl_config.json, checked once and frozen
    operations/    one module per step (read, format, filter, sort, compare, ...)
    logic.py       one function per operation; returns the PDF template
    report.py      the PDF templates
    view.py        the screen: widgets -> MtlRequest -> logic

Nothing except view.py imports tkinter.
"""

from __future__ import annotations

from typing import Any

from m_wave.core.wavepack import WavePackInfo, WavePackServices


def _create_view(page: Any, services: WavePackServices) -> Any:
    # Imported here so that importing the pack (for tests, for the registry)
    # never loads flet or the pack's screen.
    from m_wave.wavepacks.mtl.view import MtlView

    return MtlView(page, services)


WAVEPACK = WavePackInfo(
    name="MTL/CMD Comparison",
    description=(
        "Compare a PI Builder export with the MTL/CMD, append new and changed "
        "records to a verified copy, or import the current MTL from ManGo."
    ),
    create_view=_create_view,
)
