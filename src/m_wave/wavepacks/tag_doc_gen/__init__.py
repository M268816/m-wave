# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
Tag Document Generator WavePack: turn a Kepware or PI tag list into the
Kepware, PI Builder, filter-file and instrument-tag documents.

Read the files in this order:

    models.py                plain data: enums, settings, the request (no Tk)
    config.py                read-only rules from tdg_config.json, checked once
    operations/naming.py     pure string rules (prefixes, node IDs, instrument tags)
    operations/generators.py pure pandas: input rows -> one DataFrame per document
    logic.py                 one run: read, check, generate, return the PDF template
    report.py                the PDF summary
    view.py                  the screen: widgets -> TagDocRequest -> logic

Nothing except view.py imports tkinter.
"""

from __future__ import annotations

from typing import Any

from m_wave.core.wavepack import WavePackInfo, WavePackServices


def _create_view(page: Any, services: WavePackServices) -> Any:
    from m_wave.wavepacks.tag_doc_gen.view import TagDocView

    return TagDocView(page, services)


WAVEPACK = WavePackInfo(
    name="Tag Document Generator",
    description=(
        "Build Kepware, PI Builder, filter-file and instrument-tag documents "
        "from one tag list. Not yet validated."
    ),
    create_view=_create_view,
    developer_only=True,
)
