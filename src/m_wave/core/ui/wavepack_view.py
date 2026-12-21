# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
WavePackView: the base class of every WavePack screen (Flet version).

A view only does three things:
    1. builds controls (in ``build()``)
    2. turns control values into a frozen request when the user clicks "Run"
    3. hands that request to its logic module with ``start_report_run``

It never decides what a run does, never touches files, and never blocks the
event loop. The minimal view looks like this:

    class CsvProfileView(WavePackView):
        def build(self) -> ft.Control:
            self.file_row = FilePickerRow("CSV file", ["csv"])
            self.run_button = ft.FilledButton("Profile", on_click=self._on_run)
            self.run_buttons = [self.run_button]
            return ft.Column(
                [self.file_row.control, self.journal_panel.control,
                 self.run_bar(self.run_button)],
                expand=True,
            )

        async def _on_run(self, _event):
            request = ProfileRequest(csv_path=self.file_row.selected_path)
            self.start_report_run(
                title=request.csv_path.stem,
                subtitle="CSV Profile",
                build_report=lambda reporter: logic.run_profile(reporter, request),
            )

What the base class does for you:
    * creates ``self.reporter`` (journal, artifacts, notifier) for the logic
    * creates ``self.journal_panel``, ``self.progress_bar``, ``self.status_text``
    * runs the logic on a worker thread inside a report folder
    * shows ONE result dialog when it finishes
    * disables ``self.run_buttons`` and animates the progress bar while busy
    * shows journal lines and progress text as they arrive

A note on Flet and threads: every button handler (sync or ``async def``) runs
on the ONE asyncio event loop. A handler that does slow work blocks the whole
window, exactly like a slow Tk command did. Slow work therefore still goes to
the TaskRunner's worker thread via ``start_report_run`` /
``start_background_task``. Use ``async def`` handlers when you want to
``await`` a dialog or the file picker.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import flet as ft

from m_wave.core.events import LogLineEvent, MessageLevel, ProgressEvent
from m_wave.core.reporting.pdf.builder import PDFReportTemplate
from m_wave.core.reporting.report_run import RunOutcome, run_with_report
from m_wave.core.reporting.reporter import Reporter
from m_wave.core.reporting.status import RunStatus
from m_wave.core.task_runner import TaskResult
from m_wave.core.ui.busy_indicator import BusyIndicator
from m_wave.core.ui.dialogs import Dialogs
from m_wave.core.ui.journal_panel import JournalPanel
from m_wave.core.ui.theme import SPACING
from m_wave.core.wavepack import WavePackServices

_RESULT_LEVELS = {
    RunStatus.PASS: MessageLevel.INFO,
    RunStatus.FAIL: MessageLevel.WARNING,
}


class WavePackView:
    # ---- Override these class attributes in your view -------------------
    window_size: tuple[int, int] = (900, 640)  # width, height in logical pixels
    minimum_size: tuple[int, int] = (800, 560)
    help_menu_label: str | None = None  # e.g. "MTL/CMD Instructions"; None = no item

    def __init__(self, page: ft.Page, services: WavePackServices) -> None:
        self.page = page
        self.services = services
        self.preferences = services.preferences
        self.app_paths = services.app_paths
        self.dialogs: Dialogs = services.dialogs
        self.reporter = Reporter(
            services.event_queue, logo_path=services.app_paths.logo_path
        )

        # Shared controls every view uses. Place them in build().
        self.journal_panel = JournalPanel(self.preferences)
        self.progress_bar = ft.ProgressBar(value=0, expand=True, bar_height=6)
        self.busy_indicator = BusyIndicator(page)
        self.status_text = ft.Text("Ready.", expand=True, no_wrap=False)
        self.run_buttons: list[Any] = []  # disabled while a task runs

    # ------------------------------------------------------------------
    # Override in your view
    # ------------------------------------------------------------------
    def build(self) -> ft.Control:
        """Return the whole screen. Called once, when the view opens."""
        raise NotImplementedError

    def did_open(self) -> None:
        """Called once the screen is on the page (start-up work goes here)."""

    async def show_help(self) -> None:
        """Called by Help > ``help_menu_label``."""

    def on_preferences_changed(self) -> None:
        """The user changed a display preference (e.g. journal timestamps)."""

    def before_close(self) -> None:
        """The window is about to close and no task is running."""

    # ------------------------------------------------------------------
    # Layout helpers
    # ------------------------------------------------------------------
    def run_bar(self, *buttons: ft.Control) -> ft.Control:
        """The bottom strip: status text and progress on the left, buttons right."""
        return ft.Card(
            content=ft.Container(
                padding=ft.Padding.symmetric(horizontal=SPACING * 2, vertical=SPACING),
                content=ft.Row(
                    [
                        self.busy_indicator.control,
                        ft.Column(
                            [self.status_text, self.progress_bar],
                            spacing=SPACING // 2,
                            expand=True,
                        ),
                        *buttons,
                    ],
                    spacing=SPACING * 2,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
            )
        )

    async def show_text_file(self, path: Path, title: str) -> None:
        """Show an instructions file in a scrollable dialog."""
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as error:
            self.write_line(f"Could not open the instructions: {error}")
            return
        await self.dialogs.show_custom(
            ft.AlertDialog(
                title=ft.Text(title),
                scrollable=True,
                content=ft.Text(text, selectable=True),
                actions=[
                    ft.TextButton("Close", on_click=lambda _e: self.page.pop_dialog())
                ],
            )
        )

    # ------------------------------------------------------------------
    # Starting work
    # ------------------------------------------------------------------
    @property
    def is_busy(self) -> bool:
        return self.services.task_runner.is_busy

    def start_report_run(
        self,
        title: str,
        subtitle: str,
        build_report: Callable[[Reporter], PDFReportTemplate],
        on_finished: Callable[[RunOutcome], None] | None = None,
        uses_excel: bool = False,
    ) -> bool:
        """
        Run ``build_report(reporter)`` on a worker thread inside a new report
        folder. ``on_finished(outcome)`` runs on the event loop afterwards.
        Returns False if another task is still running.
        """

        def work() -> RunOutcome:
            return run_with_report(
                self.reporter,
                title,
                subtitle,
                self.app_paths.reports_dir,
                build_report,
            )

        def when_done(result: TaskResult) -> None:
            if result.succeeded:
                outcome: RunOutcome = result.value
            else:  # only if the report folder itself could not be created
                outcome = RunOutcome(
                    RunStatus.ERRORED,
                    None,
                    None,
                    f"{type(result.error).__name__}: {result.error}",
                )
            self.set_busy(False)
            self.status_text.value = f"Finished: {outcome.status.label}"
            level = _RESULT_LEVELS.get(outcome.status, MessageLevel.ERROR)
            self.dialogs.show_soon(level, outcome.summary_text, title)
            if on_finished is not None:
                on_finished(outcome)

        return self._start(title, work, when_done, uses_excel)

    def start_background_task(
        self,
        task_name: str,
        work: Callable[[], Any],
        on_done: Callable[[TaskResult], None],
        uses_excel: bool = False,
    ) -> bool:
        """
        Run a small job with no report (for example reading a file's revision).
        ``on_done(result)`` runs on the event loop.
        """

        def when_done(result: TaskResult) -> None:
            self.set_busy(False)
            self.status_text.value = "Ready."
            on_done(result)

        return self._start(task_name, work, when_done, uses_excel)

    def _start(
        self,
        task_name: str,
        work: Callable[[], Any],
        when_done: Callable[[TaskResult], None],
        uses_excel: bool,
    ) -> bool:
        if self.is_busy:
            running = self.services.task_runner.running_task_name
            self.dialogs.show_soon(
                MessageLevel.WARNING,
                f"Please wait: '{running}' is still running.",
                "Busy",
            )
            return False
        self.set_busy(True)
        self.status_text.value = f"Running: {task_name}..."
        started = self.services.task_runner.start(
            task_name, work, when_done, uses_excel
        )
        if not started:
            self.set_busy(False)
        return started

    def set_busy(self, busy: bool) -> None:
        """Disable run buttons and animate the progress bar while busy."""
        for button in self.run_buttons:
            button.disabled = busy
        # value=None is Flet's "indeterminate" (moving) bar.
        self.progress_bar.value = None if busy else 0
        if not busy:
            self.busy_indicator.stop()
        self.page.update()

    # ------------------------------------------------------------------
    # Called by the EventPump (event loop)
    # ------------------------------------------------------------------
    def show_log_line(self, entry: LogLineEvent) -> None:
        self.journal_panel.show_log_line(entry)

    def show_progress(self, event: ProgressEvent) -> None:
        if event.percent is None:
            self.status_text.value = event.message
        else:
            self.status_text.value = f"{event.message} ({event.percent:.0f}%)"
            self.progress_bar.value = max(0.0, min(event.percent / 100, 1.0))
            if self.is_busy:
                self.busy_indicator.start()

    def write_line(self, text: str) -> None:
        """A screen-only message in the journal panel (not saved anywhere)."""
        self.journal_panel.write_line(text)
