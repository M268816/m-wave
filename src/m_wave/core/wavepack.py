# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
How a WavePack introduces itself to the launcher, and what the shell hands it.

Every WavePack package exposes one ``WAVEPACK`` object in its ``__init__.py``:

    WAVEPACK = WavePackInfo(
        name="CSV Profile",
        description="Count rows, columns and blanks in a CSV file.",
        create_view=_create_view,      # imports the Flet view only when opened
    )

``app.py`` lists the WavePacks that ship (``INSTALLED_WAVEPACKS``). The
launcher shows every WavePack in the registry; developer-only packs are shown
only when the environment variable ``M_WAVE_DEV_PACKS=1`` is set.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from m_wave.core.events import EventQueue
from m_wave.core.paths import AppPaths
from m_wave.core.preferences import UserPreferences
from m_wave.core.task_runner import TaskRunner


@dataclass(frozen=True)
class WavePackServices:
    """The shared things the shell gives every WavePack view."""

    event_queue: EventQueue
    task_runner: TaskRunner
    preferences: UserPreferences
    app_paths: AppPaths
    # core.ui.dialogs.Dialogs: the ONE dialog host, so dialogs queue up and
    # never overlap. Typed as Any so this file stays free of flet.
    dialogs: Any


@dataclass(frozen=True)
class WavePackInfo:
    name: str  # shown on the launcher button and in the window title
    description: str  # one or two sentences shown next to the button
    # (page, services) -> the WavePack's view (a WavePackView)
    create_view: Callable[[Any, WavePackServices], Any]
    developer_only: bool = False  # not validated; hidden from normal users


class WavePackRegistry:
    def __init__(self) -> None:
        self._packs: dict[str, WavePackInfo] = {}

    def register(self, pack: WavePackInfo) -> None:
        if pack.name in self._packs:
            raise ValueError(f"A WavePack named {pack.name!r} is already registered.")
        self._packs[pack.name] = pack

    def available(self, include_developer_packs: bool) -> list[WavePackInfo]:
        """The packs the launcher should offer, in registration order."""
        return [
            pack
            for pack in self._packs.values()
            if include_developer_packs or not pack.developer_only
        ]
