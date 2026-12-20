"""
Plain data for the CSV Profile WavePack: what the user asked for. No tkinter.

Every WavePack has a request like this. The view fills it from the widgets
on the UI thread; the logic only ever sees this frozen copy.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from m_wave.core.paths import APP_PATHS

INSTRUCTIONS_PATH = APP_PATHS.instructions_dir / "csv_profile_instructions.txt"


@dataclass(frozen=True)
class ProfileRequest:
    csv_path: Path
    key_column: str = (
        ""  # optional: the column that should be unique (blank = first column)
    )

    @property
    def report_title(self) -> str:
        return f"Profile {self.csv_path.stem}"
