# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
Journal: the technical record of a run, written for technical reviewers.

    journal.title("COMPARING WORKBOOKS")
    journal.info("Read 1,240 rows from the MTL.")
    journal.warning("3 rows had a blank key and were skipped.")
    journal.error("12 rows did not match. See comparison_by_column.csv.")

Each entry goes to three places:
    1. journal.log in the report folder  (always with time and level)
    2. the screen, as a LogLineEvent      (time and level follow the user's
                                           display preferences)
    3. the DebugLog                       (so the developer log tells the full story)

Between runs no journal.log is open; entries still reach the screen and the
DebugLog.

Example journal.log line:
    03-Nov-2026 14:02:11|INFO    |┋ Read 1,240 rows from the MTL.
"""

from __future__ import annotations

import textwrap
import threading
from pathlib import Path
from typing import TextIO

from m_wave.core.app_info import display_datetime, now_local
from m_wave.core.debug_log import DebugLog
from m_wave.core.events import EventQueue, LogLineEvent

LINE_WIDTH = 88  # characters per journal line
LEVEL_WIDTH = len("QUESTION")
MARK = "┋ "


def format_journal_entry(entry: LogLineEvent, show_time: bool, show_level: bool) -> str:
    """
    Turn an entry into text. The first line gets the time/level prefix; any
    further lines are indented to line up underneath it.
    """
    prefix = ""
    if show_time:
        prefix += display_datetime(entry.time) + "|"
    if show_level:
        prefix += f"{entry.level:<{LEVEL_WIDTH}}|{MARK}"
    indent = " " * len(prefix)
    return "\n".join(
        (prefix if number == 0 else indent) + line
        for number, line in enumerate(entry.lines)
    )


def wrap_text(text: str, width: int = LINE_WIDTH) -> tuple[str, ...]:
    """Keep the line breaks in ``text`` and wrap lines longer than ``width``."""
    lines: list[str] = []
    for line in text.splitlines() or [""]:
        lines.extend(textwrap.wrap(line, width=width) or [""])
    return tuple(lines)


def title_box(text: str, width: int = LINE_WIDTH) -> tuple[str, ...]:
    return (
        "╔" + "═" * (width - 2) + "╗",
        "║ " + text.center(width - 4) + " ║",
        "╚" + "═" * (width - 2) + "╝",
    )


def subtitle_box(text: str, width: int = LINE_WIDTH) -> tuple[str, ...]:
    return (
        "┌" + "─" * (width - 2) + "┐",
        "│ " + text.center(width - 4) + " │",
        "└" + "─" * (width - 2) + "┘",
    )


class Journal:
    """The Reporter opens and closes the file; WavePack code only writes."""

    def __init__(self, event_queue: EventQueue | None = None) -> None:
        self._event_queue = event_queue
        self._file: TextIO | None = None
        self._lock = threading.Lock()  # the worker and UI thread may both write
        self._debug = DebugLog()
        self.file_path: Path | None = None

    # ------------------------------------------------------------------
    # Writing
    # ------------------------------------------------------------------
    def info(self, text: str) -> None:
        self._write("INFO", wrap_text(text), text)

    def warning(self, text: str) -> None:
        self._write("WARNING", wrap_text(text), text)

    def error(self, text: str) -> None:
        """A problem a reviewer must know about. Tracebacks go to the DebugLog."""
        self._write("ERROR", wrap_text(text), text)

    def question(self, text: str) -> None:
        """Written by the Notifier when it asks the user something."""
        self._write("QUESTION", wrap_text(text), text)

    def answer(self, text: str) -> None:
        """Written by the Notifier with the user's answer."""
        self._write("ANSWER", wrap_text(text), text)

    def title(self, text: str) -> None:
        """Double-line box. Once per run or per major stage."""
        self._write("INFO", title_box(text), text)

    def subtitle(self, text: str) -> None:
        """Single-line box."""
        self._write("INFO", subtitle_box(text), text)

    def heading(self, text: str) -> None:
        """──── text ──── for steps inside a stage."""
        self._write("INFO", (f" {text} ".center(LINE_WIDTH, "─"),), text)

    def divider(self) -> None:
        self._write("INFO", ("═" * LINE_WIDTH,), debug_text=None)

    def error_banner(self, text: str) -> None:
        """X===== TEXT =====X  so a failure is easy to find when scrolling."""
        line = "X" + f" {text.upper()} ".center(LINE_WIDTH - 2, "=") + "X"
        self._write("ERROR", (line,), text)

    def error_divider(self) -> None:
        self._write("ERROR", ("~" * LINE_WIDTH,), debug_text=None)

    # ------------------------------------------------------------------
    # journal.log (used by the Reporter)
    # ------------------------------------------------------------------
    def open_file(self, file_path: Path) -> None:
        self.close_file()
        file_path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock:
            # Kept open for the whole run, closed by close_file().
            self._file = open(file_path, "w", encoding="utf-8")  # noqa: SIM115
            self.file_path = file_path

    def close_file(self) -> None:
        with self._lock:
            if self._file is not None:
                self._file.close()
            self._file = None
            self.file_path = None

    # ------------------------------------------------------------------
    def _write(
        self, level: str, lines: tuple[str, ...], debug_text: str | None
    ) -> None:
        entry = LogLineEvent(now_local(), level, lines)

        with self._lock:
            if self._file is not None:
                self._file.write(format_journal_entry(entry, True, True) + "\n")
                self._file.flush()  # complete even if the app crashes

        if self._event_queue is not None:
            self._event_queue.post(entry)

        if debug_text is not None:
            # caller_depth=3 points the debug log at the WavePack line, not here.
            if level == "ERROR":
                self._debug.error("[journal] %s", debug_text, caller_depth=3)
            elif level == "WARNING":
                self._debug.warning("[journal] %s", debug_text, caller_depth=3)
            else:
                self._debug.info("[journal] %s", debug_text, caller_depth=3)
