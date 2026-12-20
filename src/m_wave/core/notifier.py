# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
Notifier: how a worker thread talks to the person at the screen.

    notifier.progress("Reading the MTL table...")
    notifier.warning("The file has hidden sheets.")
    if notifier.ask("3 rows have blank keys. Continue without them?"):
        ...

Each call becomes an event on the EventQueue (see events.py). The shell shows
it on the UI side (the event loop). This module never imports flet.

Without an EventQueue (tests, scripts) the Notifier is "headless": messages go
to the debug log only, and ``ask`` returns its ``default``.

Rules for WavePack logic:
    * Use ``ask`` only when the run genuinely cannot decide by itself.
    * Do not announce the result with a pop-up. The view shows ONE result
      pop-up when the run finishes.
    * Every question and answer is written to the journal automatically, so
      reviewers can see what was decided and by whom.
"""

from __future__ import annotations

import threading
from typing import TYPE_CHECKING

from m_wave.core.debug_log import DebugLog
from m_wave.core.events import (
    EventQueue,
    MessageEvent,
    MessageLevel,
    ProgressEvent,
    QuestionEvent,
)

if TYPE_CHECKING:
    from m_wave.core.reporting.journal import Journal

# A question nobody answers for this long is treated as "no answer". Long
# enough for a coffee break; short enough that Excel is not held open all day.
DEFAULT_QUESTION_TIMEOUT_SECONDS = 30 * 60


class Notifier:
    def __init__(
        self, event_queue: EventQueue | None = None, journal: Journal | None = None
    ) -> None:
        self._event_queue = event_queue
        self._journal = journal
        self._debug = DebugLog()
        self._ui_thread = threading.current_thread()

    @property
    def is_headless(self) -> bool:
        return self._event_queue is None

    # ------------------------------------------------------------------
    # Fire and forget
    # ------------------------------------------------------------------
    def progress(self, message: str, percent: float | None = None) -> None:
        """Update the status line of the active view."""
        self._post(ProgressEvent(message, percent))

    def info(self, text: str, title: str = "Information") -> None:
        self._debug.info("Pop-up (info): %s", text, caller_depth=2)
        self._post(MessageEvent(MessageLevel.INFO, title, text))

    def warning(self, text: str, title: str = "Warning") -> None:
        self._debug.warning("Pop-up (warning): %s", text, caller_depth=2)
        self._post(MessageEvent(MessageLevel.WARNING, title, text))

    def error(self, text: str, title: str = "Error") -> None:
        self._debug.error("Pop-up (error): %s", text, caller_depth=2)
        self._post(MessageEvent(MessageLevel.ERROR, title, text))

    # ------------------------------------------------------------------
    # Questions
    # ------------------------------------------------------------------
    def ask(
        self,
        text: str,
        title: str = "Input needed",
        yes_text: str = "Yes",
        no_text: str = "No",
        default: bool = False,
        timeout_seconds: float | None = DEFAULT_QUESTION_TIMEOUT_SECONDS,
    ) -> bool:
        """
        Ask a yes/no question from a WORKER thread and wait for the answer.

        Returns True for ``yes_text``. Returns ``default`` when there is no
        screen (headless), when the window is closing, or after the timeout.
        """
        if threading.current_thread() is self._ui_thread and not self.is_headless:
            raise RuntimeError(
                "Notifier.ask() waits for the UI thread, so it cannot be called "
                "from the UI thread. In a view, use core.ui.dialogs instead."
            )

        if self._journal is not None:
            self._journal.question(f"{text}  [{yes_text} / {no_text}]")

        answer = self._ask_and_wait(text, title, yes_text, no_text, timeout_seconds)
        if answer is None:
            self._debug.warning("No answer to %r. Using default=%s.", text, default)
            answer = default

        if self._journal is not None:
            self._journal.answer(yes_text if answer else no_text)
        return answer

    def _ask_and_wait(
        self,
        text: str,
        title: str,
        yes_text: str,
        no_text: str,
        timeout_seconds: float | None,
    ) -> bool | None:
        if self._event_queue is None:
            return None
        question = QuestionEvent(title, text, yes_text, no_text)
        self._debug.info("Question: %s", text, caller_depth=3)
        if not self._event_queue.post(question):
            return None  # the window is closing
        try:
            return question.wait_for_answer(timeout_seconds)
        finally:
            self._event_queue.question_finished(question)

    def _post(self, event: MessageEvent | ProgressEvent) -> None:
        if self._event_queue is not None:
            self._event_queue.post(event)
