"""
CSV Profile WavePack: the STARTER pack. Copy this folder to begin a new one.

It profiles any CSV (rows, blanks, distinct values, duplicate keys) and shows
every part a WavePack needs, in the smallest form:

    models.py   the request (plain data)
    logic.py    the work (no tkinter), returns the PDF template
    report.py   the PDF template
    view.py     the screen
    __init__.py this file: registers the pack with WAVEPACK

See docs/WAVEPACK_PRIMER.md for a walk-through.
"""

from __future__ import annotations

from typing import Any

from m_wave.core.wavepack import WavePackInfo, WavePackServices


def _create_view(page: Any, services: WavePackServices) -> Any:
    from m_wave.wavepacks.csv_profile.view import CsvProfileView

    return CsvProfileView(page, services)


WAVEPACK = WavePackInfo(
    name="CSV Profile (starter pack)",
    description="Count rows, blanks and duplicate keys in any CSV. The example to copy.",
    create_view=_create_view,
    developer_only=True,
)
