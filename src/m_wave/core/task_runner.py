# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
TaskRunner: runs ONE job at a time on a worker thread.

    def work():                       # runs on the worker thread
        return read_revision(path)

    def when_done(result: TaskResult):  # runs on the UI thread afterwards
        if result.succeeded:
            revision_label.config(text=result.value)

    task_runner.start("Read revision", work, when_done)

Why one at a time: every M-WAVE job drives Excel or writes a report folder,
and two at once would fight over both. ``is_busy`` is what the window checks
before it lets the user close the app.

The result reaches the UI thread as a CallbackEvent on the EventQueue, so
``when_done`` may safely touch widgets.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Self

from m_wave.core.debug_log import DebugLog
from m_wave.core.events import CallbackEvent, EventQueue


@dataclass(frozen=True)
class TaskResult:
    task_name: str
    value: Any = None
    error: BaseException | None = None

    @property
    def succeeded(self) -> bool:
        return self.error is None


class WindowsComSession:
    """
    Excel (through xlwings) needs COM initialised on the thread that uses it.
    Does nothing on other operating systems or when pywin32 is missing.
    """

    def __init__(self, enabled: bool) -> None:
        self._pythoncom: Any = None
        if enabled:
            try:
                import pythoncom  # pywin32, Windows only

                self._pythoncom = pythoncom
            except ImportError:
                self._pythoncom = None

    def __enter__(self) -> Self:
        if self._pythoncom is not None:
            self._pythoncom.CoInitialize()
        return self

    def __exit__(self, *exc_info: object) -> None:
        if self._pythoncom is not None:
            self._pythoncom.CoUninitialize()


class TaskRunner:
    def __init__(self, event_queue: EventQueue) -> None:
        self._event_queue = event_queue
        self._debug = DebugLog()
        self._lock = threading.Lock()
        self._running_task_name: str | None = None

    @property
    def is_busy(self) -> bool:
        """True from ``start`` until ``on_done`` has finished on the UI thread."""
        return self._running_task_name is not None

    @property
    def running_task_name(self) -> str | None:
        return self._running_task_name

    def start(
        self,
        task_name: str,
        work: Callable[[], Any],
        on_done: Callable[[TaskResult], None],
        uses_excel: bool = False,
    ) -> bool:
        """
        Start ``work`` on a worker thread. Returns False, and starts nothing,
        if another task is still running.
        """
        with self._lock:
            if self._running_task_name is not None:
                return False
            self._running_task_name = task_name

        thread = threading.Thread(
            target=self._run_on_worker,
            args=(task_name, work, on_done, uses_excel),
            name=f"Task-{task_name}"[:30],
            daemon=True,  # the close guard waits for is_busy to clear
        )
        try:
            thread.start()
        except RuntimeError:
            self._running_task_name = None
            raise
        return True

    def _run_on_worker(
        self,
        task_name: str,
        work: Callable[[], Any],
        on_done: Callable[[TaskResult], None],
        uses_excel: bool,
    ) -> None:
        self._debug.info("Task started: %s", task_name)
        try:
            with WindowsComSession(enabled=uses_excel):
                result = TaskResult(task_name, value=work())
        except Exception as error:  # noqa: BLE001 - handed to on_done, never lost
            self._debug.error("Task '%s' failed", task_name, error=error)
            result = TaskResult(task_name, error=error)

        delivered = self._event_queue.post(
            CallbackEvent(self._finish_on_ui_thread, (result, on_done))
        )
        if not delivered:  # the window closed while the task was running
            self._running_task_name = None

    def _finish_on_ui_thread(
        self, result: TaskResult, on_done: Callable[[TaskResult], None]
    ) -> None:
        try:
            on_done(result)
        finally:
            self._running_task_name = None
            self._debug.info("Task finished: %s", result.task_name)
