# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
The MTL WavePack screen.

    +-- Files ---------------------------------------------------------+
    | [MTL/CMD workbook: path .................] [Pick file] [Import]  |
    | [PI Builder CSV:   path .................] [Pick file]           |
    +-- Options -------------------------------------------------------+
    | [Filter ......................................................]  |
    | [MTL/CMD table      v]  [Security v]                   Rev: 12   |
    +-- Journal -------------------------------------------------------+
    | ...                                                              |
    +------------------------------------------------------------------+
    | status text / progress       [Compare | Append]   [Run]          |

This file only builds controls and turns their values into an ``MtlRequest``.
Everything the run does is in ``logic.py``.
"""

from __future__ import annotations

import os
import sys
import time
import webbrowser
from pathlib import Path
from typing import Any

import flet as ft

from m_wave.core.events import MessageLevel
from m_wave.core.json_files import JsonFileError
from m_wave.core.reporting.report_run import RunOutcome
from m_wave.core.reporting.status import RunStatus
from m_wave.core.task_runner import TaskResult
from m_wave.core.ui.file_row import FilePickerRow
from m_wave.core.ui.theme import SPACING, section
from m_wave.core.ui.wavepack_view import WavePackView
from m_wave.wavepacks.mtl import logic
from m_wave.wavepacks.mtl.config import MtlConfig, MtlConfigError, load_mtl_config
from m_wave.wavepacks.mtl.models import (
    DEMO_VIDEO_PATH,
    INSTRUCTIONS_PATH,
    MtlRequest,
    Operation,
    stored_mtl_path,
)
from m_wave.wavepacks.mtl.operations.inputs import read_last_revision

EXCEL_EXTENSIONS = ["xlsx", "xlsm"]
CSV_EXTENSIONS = ["csv"]

REVISION_NOT_READ = "Not read yet"
REVISION_READING = "Reading..."
REVISION_UNREADABLE = "Unreadable"

SECURITY_NOT_CHOSEN = "Please select"
SECURITY_CHOICES = {SECURITY_NOT_CHOSEN: None, "Yes": True, "No": False}


class MtlView(WavePackView):
    window_size = (980, 760)
    minimum_size = (880, 640)
    help_menu_label = "MTL/CMD Instructions"

    def build(self) -> ft.Control:
        self.config: MtlConfig | None = None
        self._config_problem: str | None = None
        try:
            self.config = load_mtl_config()
        except (MtlConfigError, JsonFileError) as error:
            self._config_problem = str(error)

        self._build_file_section()
        self._build_options_section()
        self._build_run_controls()

        self.write_line("Welcome to M-WAVE. Choose your files to start.")
        self.write_line("Help > MTL/CMD Instructions explains each step.")
        if self.config is None:
            self.write_line(
                "The MTL configuration could not be loaded. See the error dialog."
            )
            for button in self.run_buttons:
                button.disabled = True

        return ft.Column(
            [
                self.file_section,
                self.options_section,
                self.journal_panel.control,
                self.run_bar(self.operation_choice, self.run_button),
            ],
            expand=True,
            spacing=SPACING,
        )

    def did_open(self) -> None:
        if self._config_problem is not None:
            self.dialogs.show_soon(
                MessageLevel.ERROR, self._config_problem, "MTL configuration problem"
            )
        else:
            self._select_stored_mtl()

    # ------------------------------------------------------------------
    # Building the screen
    # ------------------------------------------------------------------
    def _build_file_section(self) -> None:
        self.import_button = ft.FilledTonalButton(
            "Import",
            icon=ft.Icons.CLOUD_DOWNLOAD_OUTLINED,
            tooltip="Download the current effective MTL from ManGo",
            on_click=self._on_import_clicked,
        )
        self.mtl_row = FilePickerRow(
            "MTL/CMD workbook",
            EXCEL_EXTENSIONS,
            placeholder="Pick a file or Import the current one from ManGo.",
            on_file_picked=self._select_mtl,
            extra_buttons=[self.import_button],
        )
        self.pi_builder_row = FilePickerRow(
            "PI Builder CSV", CSV_EXTENSIONS, placeholder="Pick the PI Builder export."
        )
        self.file_section = section(
            "Files", self.mtl_row.control, self.pi_builder_row.control
        )

    def _build_options_section(self) -> None:
        worksheet_names = self.config.worksheet_names if self.config else []
        self.filter_field = ft.TextField(
            label="Filter (compare only)",
            hint_text="e.g. *TIC-101*",
            dense=True,
            expand=1,
        )
        self.worksheet_box = ft.Dropdown(
            label="MTL/CMD table",
            options=[ft.DropdownOption(name) for name in worksheet_names],
            value=worksheet_names[0] if worksheet_names else None,
            dense=True,
            expand=2,
        )
        self.security_box = ft.Dropdown(
            label="Check security strings",
            options=[ft.DropdownOption(choice) for choice in SECURITY_CHOICES],
            value=SECURITY_NOT_CHOSEN,
            dense=True,
            expand=1,
        )
        self.revision_field = ft.TextField(
            label="MTL revision",
            value=REVISION_NOT_READ,
            read_only=True,
            dense=True,
            width=140,
        )
        self.options_section = section(
            "Options",
            ft.Row(
                [
                    self.filter_field,
                ],
                spacing=SPACING,
            ),
            ft.Row(
                [
                    self.revision_field,
                    self.worksheet_box,
                    self.security_box,
                ],
                spacing=SPACING,
            ),
        )

    def _build_run_controls(self) -> None:
        self.operation_choice = ft.SegmentedButton(
            selected=[Operation.COMPARE.value],
            segments=[
                ft.Segment(
                    value=Operation.COMPARE.value,
                    label=ft.Text("Compare"),
                    icon=ft.Icon(ft.Icons.COMPARE_ARROWS),
                ),
                ft.Segment(
                    value=Operation.APPEND.value,
                    label=ft.Text("Append"),
                    icon=ft.Icon(ft.Icons.PLAYLIST_ADD),
                ),
            ],
        )
        self.run_button = ft.FilledButton(
            "Run", icon=ft.Icons.PLAY_ARROW, on_click=self._on_run_clicked
        )
        self.run_buttons = [
            self.run_button,
            self.import_button,
            self.mtl_row,
            self.pi_builder_row,
            self.operation_choice,
        ]

    # ------------------------------------------------------------------
    # The MTL file and its revision
    # ------------------------------------------------------------------
    def _select_stored_mtl(self) -> None:
        """At start-up: select the previously imported MTL, if there is one."""
        assert self.config is not None
        stored_path = stored_mtl_path(self.config.document_number)
        if stored_path.is_file():
            self.write_line(f"Found the imported MTL: {stored_path.name}")
            self._select_mtl(stored_path)
        else:
            self.write_line(
                "No imported MTL yet. Use Import to download the current one."
            )

    def _on_revision_read(self, path: Path, result: TaskResult) -> None:
        selected = self.mtl_row.selected_path
        if selected != path:
            self.write_line(
                f"Ignored the revision of {path.name}; another file is selected now."
            )
            if selected is not None:
                self._read_revision(selected)
            return
        if result.succeeded:
            self.revision_field.value = str(result.value)
            self.write_line(f"Selected MTL revision: {result.value}")
            self.write_line("If this is not the current revision, use Import.")
        else:
            self.revision_field.value = REVISION_UNREADABLE
            self.write_line(f"Could not read the MLT revision: {result.error}")

    def _read_revision(self, path: Path) -> None:
        self.revision_field.value = REVISION_READING
        self.write_line(f"Reading the revision of {path.name}...")

        def work() -> str:
            started = time.perf_counter()
            revision = read_last_revision(path)
            self.reporter.debug.info(
                "Read revision of %s in %.1f s",
                path.name,
                time.perf_counter() - started,
            )
            return revision

        self.start_background_task(
            "Reading the MTL revision.",
            work=work,
            on_done=lambda result: self._on_revision_read(path, result),
        )

    def _select_mtl(self, path: Path) -> None:
        """Show the file and read its revision on a worker thread (openpyxl, no Excel)."""
        self.mtl_row.set_path(path)
        self._read_revision(path)

    @property
    def shown_revision(self) -> str | None:
        text = (self.revision_field.value or "").strip()
        if text in (REVISION_NOT_READ, REVISION_READING, REVISION_UNREADABLE, ""):
            return None
        return text

    # ------------------------------------------------------------------
    # Buttons
    # ------------------------------------------------------------------
    def _on_import_clicked(self, _event: ft.Event[ft.Button]) -> None:
        request = MtlRequest(
            operation=Operation.DOWNLOAD,
            worksheet_name=self.worksheet_box.value or "",
            mtl_path=None,
            pi_builder_path=None,
        )
        self.start_report_run(
            title=request.report_title,
            subtitle=request.operation.subtitle,
            build_report=lambda reporter: logic.run_download(reporter, request),
            on_finished=self._on_import_finished,
        )

    def _on_import_finished(self, outcome: RunOutcome) -> None:
        if outcome.status is RunStatus.PASS and self.config is not None:
            self._select_mtl(stored_mtl_path(self.config.document_number))

    async def _on_run_clicked(self, _event: ft.Event[ft.Button]) -> None:
        request = self._request_from_screen()
        if isinstance(request, str):
            await self.dialogs.warning(request, title="Before you run")
            return
        self.start_report_run(
            title=request.report_title,
            subtitle=request.operation.subtitle,
            build_report=lambda reporter: self._logic_for(request)(reporter, request),
            # Only Append starts Excel (to write the copy). Compare reads the
            # file with openpyxl and needs no Excel at all.
            uses_excel=request.operation is Operation.APPEND,
        )

    @staticmethod
    def _logic_for(request: MtlRequest) -> Any:
        return (
            logic.run_append
            if request.operation is Operation.APPEND
            else logic.run_compare
        )

    def _request_from_screen(self) -> MtlRequest | str:
        """Read every control once. Returns the request, or what is missing."""
        problems = []
        if self.mtl_row.selected_path is None:
            problems.append("Pick the MTL/CMD workbook, or use Import.")
        elif self.revision_field.value == REVISION_READING:
            problems.append(
                "The MTL revision is still being read. Wait a moment, then try again."
            )
        elif self.shown_revision is None:
            problems.append("The MTL revision has not been read. Pick the file again.")
        if self.pi_builder_row.selected_path is None:
            problems.append("Pick the PI Builder CSV.")
        check_security = SECURITY_CHOICES.get(self.security_box.value or "")
        if check_security is None:
            problems.append("Choose whether to check security strings.")
        if problems:
            return "\n".join(problems)

        operation = Operation(self.operation_choice.selected[0])
        filter_text = (self.filter_field.value or "").strip()
        if operation is Operation.APPEND and filter_text:
            self.write_line(
                "Append uses the whole PI Builder CSV; the filter is ignored."
            )
            filter_text = ""
        return MtlRequest(
            operation=operation,
            worksheet_name=self.worksheet_box.value or "",
            mtl_path=self.mtl_row.selected_path,
            pi_builder_path=self.pi_builder_row.selected_path,
            filter_text=filter_text,
            check_security=bool(check_security),
            expected_revision=self.shown_revision,
        )

    # ------------------------------------------------------------------
    # Help
    # ------------------------------------------------------------------
    async def show_help(self) -> None:
        if sys.platform == "win32" and DEMO_VIDEO_PATH.is_file():
            os.startfile(DEMO_VIDEO_PATH)  # nosec B606 - a file shipped with the app
        elif self.config is not None and self.config.help_video_url:
            webbrowser.open(self.config.help_video_url)
        else:
            self.write_line(f"The demo video was not found at {DEMO_VIDEO_PATH}.")
        await self.show_text_file(INSTRUCTIONS_PATH, self.help_menu_label or "Help")
