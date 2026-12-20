# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
JournalPanel: the read-only "Journal" box of a view.

    panel = JournalPanel(preferences)
    panel.write_line("Welcome! Pick your files to start.")   # screen only
    panel.show_log_line(event)                              # a journal entry

UI side only. Journal entries arrive here from the EventPump, which updates
the page once per batch, so a busy run does not redraw for every line.

The screen keeps the newest MAX_LINES lines. Nothing is lost: the full journal
is always saved as journal.log in the report folder.
"""

from __future__ import annotations

import flet as ft

from m_wave.core.events import LogLineEvent
from m_wave.core.preferences import UserPreferences
from m_wave.core.reporting.journal import format_journal_entry
from m_wave.core.ui.theme import JOURNAL_TEXT_STYLE, SPACING

MAX_LINES = 5000

_LEVEL_COLOURS = {
    "WARNING": ft.Colors.AMBER,
    "ERROR": ft.Colors.ERROR,
    "QUESTION": ft.Colors.PRIMARY,
    "ANSWER": ft.Colors.PRIMARY,
}


class JournalPanel:
    def __init__(self, preferences: UserPreferences, title: str = "Journal") -> None:
        self._preferences = preferences
        self.lines = ft.ListView(expand=True, spacing=0, auto_scroll=True)
        self.control = ft.Card(
            expand=True,
            content=ft.Container(
                expand=True,
                padding=SPACING * 2,
                content=ft.Column(
                    [
                        ft.Row(
                            [
                                ft.Text(title, weight=ft.FontWeight.BOLD),
                                ft.IconButton(
                                    ft.Icons.CLEAR_ALL,
                                    tooltip="Clear the screen (journal.log keeps everything)",
                                    on_click=lambda _e: self.clear(),
                                ),
                            ],
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        ),
                        self.lines,
                    ],
                    expand=True,
                    spacing=SPACING // 2,
                ),
            ),
        )

    def write_line(self, text: str) -> None:
        """A screen-only message. It is NOT written to any report."""
        self._append(text, colour=ft.Colors.ON_SURFACE_VARIANT)

    def show_log_line(self, entry: LogLineEvent) -> None:
        """A journal entry, shown with the user's time / level preferences."""
        self._append(
            format_journal_entry(
                entry,
                show_time=self._preferences.show_timestamps,
                show_level=self._preferences.show_message_types,
            ),
            colour=_LEVEL_COLOURS.get(entry.level),
        )

    def clear(self) -> None:
        self.lines.controls.clear()

    def _append(self, text: str, colour: str | None = None) -> None:
        self.lines.controls.append(
            ft.Text(
                text,
                style=JOURNAL_TEXT_STYLE,
                color=colour,
                selectable=True,
            )
        )
        overflow = len(self.lines.controls) - MAX_LINES
        if overflow > 0:
            del self.lines.controls[:overflow]
