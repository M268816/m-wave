# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
The user's saved settings.

    store = PreferencesStore(APP_PATHS.user_prefs_dir / "user_preferences.json")
    preferences = store.load()          # never raises: falls back to defaults
    preferences.theme = "teal-dark"
    store.save(preferences)             # raises JsonFileError if the disk write fails

A missing or damaged file never stops the app. ``store.load_problem`` holds a
one-line explanation the window can show once.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from m_wave.core.json_files import JsonFileError, read_json_object, write_json_atomic

DEFAULT_THEME = "indigo-light"  # "<accent>-<light|dark>", see core/ui/theme.py

# The JSON key names are kept from earlier versions so old files still load.
_KEY_THEME = "theme"
_KEY_SHOW_TIMESTAMPS = "use_timestamps"
_KEY_SHOW_MESSAGE_TYPES = "use_msg_types"


@dataclass
class UserPreferences:
    theme: str = DEFAULT_THEME
    show_timestamps: bool = False  # journal lines on screen start with the time
    show_message_types: bool = False  # ... and with INFO / WARNING / ERROR


class PreferencesStore:
    def __init__(self, file_path: Path) -> None:
        self.file_path = file_path
        self.load_problem: str | None = None

    def load(self) -> UserPreferences:
        """Read the saved preferences, or return defaults if there are none."""
        self.load_problem = None
        if not self.file_path.exists():
            return UserPreferences()
        try:
            data = read_json_object(self.file_path)
        except JsonFileError as error:
            self.load_problem = f"Your saved preferences could not be read: {error}"
            return UserPreferences()

        return UserPreferences(
            theme=str(data.get(_KEY_THEME, DEFAULT_THEME)),
            show_timestamps=bool(data.get(_KEY_SHOW_TIMESTAMPS, False)),
            show_message_types=bool(data.get(_KEY_SHOW_MESSAGE_TYPES, False)),
        )

    def save(self, preferences: UserPreferences) -> None:
        write_json_atomic(
            self.file_path,
            {
                _KEY_THEME: preferences.theme,
                _KEY_SHOW_TIMESTAMPS: preferences.show_timestamps,
                _KEY_SHOW_MESSAGE_TYPES: preferences.show_message_types,
            },
        )
