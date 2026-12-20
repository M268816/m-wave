"""
The CSV Profile screen. A complete WavePack view in about 60 lines:
build controls, read them into a ProfileRequest, call start_report_run.
"""

from __future__ import annotations

import flet as ft

from m_wave.core.ui.file_row import FilePickerRow
from m_wave.core.ui.theme import SPACING, section
from m_wave.core.ui.wavepack_view import WavePackView
from m_wave.wavepacks.csv_profile import logic
from m_wave.wavepacks.csv_profile.models import INSTRUCTIONS_PATH, ProfileRequest


class CsvProfileView(WavePackView):
    window_size = (820, 600)
    minimum_size = (700, 500)
    help_menu_label = "CSV Profile Instructions"

    def build(self) -> ft.Control:
        # 1. Controls
        self.file_row = FilePickerRow("CSV file", ["csv"], "Pick any CSV file.")
        self.key_column = ft.TextField(
            label="Key column (optional)",
            hint_text="Checked for duplicate values",
            dense=True,
            width=320,
        )
        self.run_button = ft.FilledButton(
            "Profile", icon=ft.Icons.PLAY_ARROW, on_click=self._on_run_clicked
        )

        # 2. Tell the base class which controls to disable while a run is busy
        self.run_buttons = [self.run_button, self.file_row]
        self.write_line("Pick a CSV file and click Profile.")

        # 3. The layout: inputs on top, journal in the middle, run bar below
        return ft.Column(
            [
                section("Input", self.file_row.control, self.key_column),
                self.journal_panel.control,
                self.run_bar(self.run_button),
            ],
            expand=True,
            spacing=SPACING,
        )

    async def _on_run_clicked(self, _event: ft.Event[ft.Button]) -> None:
        # 4. Read the controls ONCE, on the event loop, into a frozen request
        if self.file_row.selected_path is None:
            await self.dialogs.warning("Pick a CSV file first.", title="Before you run")
            return
        request = ProfileRequest(
            self.file_row.selected_path, self.key_column.value or ""
        )

        # 5. Hand the request to the logic; the base class does the rest
        self.start_report_run(
            title=request.report_title,
            subtitle="CSV Profile",
            build_report=lambda reporter: logic.run_profile(reporter, request),
        )

    async def show_help(self) -> None:
        await self.show_text_file(INSTRUCTIONS_PATH, self.help_menu_label or "Help")
