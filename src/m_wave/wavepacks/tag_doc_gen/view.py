# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
The Tag Document Generator screen: controls only.

It reads control values on the event loop, builds a frozen TagDocRequest, and
hands it to ``logic.run_tag_docs``. It never decides what a run does.
"""

from __future__ import annotations

import flet as ft

from m_wave.core.events import MessageLevel
from m_wave.core.ui.file_row import FilePickerRow
from m_wave.core.ui.theme import SPACING, section
from m_wave.core.ui.wavepack_view import WavePackView
from m_wave.wavepacks.tag_doc_gen import logic
from m_wave.wavepacks.tag_doc_gen.config import (
    INSTRUCTIONS_PATH,
    TDGConfig,
    TDGConfigError,
    load_config,
)
from m_wave.wavepacks.tag_doc_gen.models import (
    GENERATORS_FOR_FILE,
    DocGeneratorType,
    TagDocRequest,
    TagFileType,
    TagSettings,
)


class TagDocView(WavePackView):
    window_size = (900, 820)
    minimum_size = (820, 700)
    help_menu_label = "Tag Document Generator Instructions"

    def build(self) -> ft.Control:
        self.config: TDGConfig | None = None
        self._config_problem: str | None = None
        try:
            self.config = load_config()
        except TDGConfigError as error:
            self._config_problem = str(error)

        self.input_row = FilePickerRow(
            "Input tag list", ["csv"], "Select a Kepware or PI tag CSV."
        )
        self.file_type_box = ft.Dropdown(
            label="Input file type",
            options=[ft.DropdownOption(t.value) for t in TagFileType],
            value=TagFileType.NONE.value,
            on_select=self._on_file_type_selected,
            expand=True,
        )
        self.generator_box = ft.Dropdown(
            label="Document to generate",
            options=[ft.DropdownOption(DocGeneratorType.NONE.value)],
            value=DocGeneratorType.NONE.value,
            width=340,
        )
        self.run_button = ft.FilledButton(
            "Generate", icon=ft.Icons.PLAY_ARROW, on_click=self._on_generate_clicked
        )
        self.run_buttons = [self.run_button, self.input_row]

        self.equipment_code = _text("Equipment Code", "PL12")
        self.kepware_channel = _text("Kepware Channel", "ED044")
        self.kepware_device = _text("Kepware Device", "DRTSTDC")
        self.department_code = _text("Department Code", "EXP")
        self.tag_prefix_length = _whole_number("PI Tag Prefix Length", 15)
        self.node_id_prefix = _text("NodeId Prefix", "ns=2;s=")
        self.namespace_index = _whole_number("NamespaceIndex", 2)
        self.report_name = _text("Report Name (optional)", "")

        settings = ft.ResponsiveRow(
            [
                ft.Container(field, col={"sm": 12, "md": 6})
                for field in (
                    self.equipment_code,
                    self.department_code,
                    self.kepware_channel,
                    self.kepware_device,
                    self.node_id_prefix,
                    self.namespace_index,
                    self.tag_prefix_length,
                    self.report_name,
                )
            ],
            spacing=SPACING,
            run_spacing=SPACING,
        )

        self.write_line("Choose an input file, check the form, then pick a document.")
        if self.config is None:
            self.run_button.disabled = True

        return ft.Column(
            [
                section("Input", self.input_row.control, self.file_type_box),
                section("Settings", settings),
                self.journal_panel.control,
                self.run_bar(self.generator_box, self.run_button),
            ],
            expand=True,
            spacing=SPACING,
        )

    def did_open(self) -> None:
        if self._config_problem is not None:
            self.dialogs.show_soon(
                MessageLevel.ERROR,
                self._config_problem,
                "Tag Document Generator configuration",
            )

    # ------------------------------------------------------------------
    # Handlers
    # ------------------------------------------------------------------
    def _on_file_type_selected(self, _event: ft.Event[ft.Dropdown]) -> None:
        file_type = TagFileType(self.file_type_box.value)
        self.generator_box.options = [
            ft.DropdownOption(g.value) for g in GENERATORS_FOR_FILE[file_type]
        ]
        self.generator_box.value = DocGeneratorType.NONE.value

    async def _on_generate_clicked(self, _event: ft.Event[ft.Button]) -> None:
        request = self._request_from_screen()
        if isinstance(request, str):
            await self.dialogs.warning(request, title="Before you generate")
            return
        if self.config is None:
            return
        config = self.config
        self.start_report_run(
            title=request.title,
            subtitle=f"Tag documents: {request.generator.value}",
            build_report=lambda reporter: logic.run_tag_docs(reporter, request, config),
        )

    def _request_from_screen(self) -> TagDocRequest | str:
        """The request, or a text saying what is missing."""
        input_path = self.input_row.selected_path
        file_type = TagFileType(self.file_type_box.value)
        generator = DocGeneratorType(self.generator_box.value)
        problems = []
        if input_path is None:
            problems.append("Pick the input tag list.")
        if file_type is TagFileType.NONE:
            problems.append("Choose the input file type.")
        if generator is DocGeneratorType.NONE:
            problems.append("Choose the document to generate.")
        if problems or input_path is None:
            return "\n".join(problems)
        return TagDocRequest(
            input_path=input_path,
            file_type=file_type,
            generator=generator,
            settings=TagSettings(
                equipment_code=self.equipment_code.value or "",
                kepware_channel=self.kepware_channel.value or "",
                kepware_device=self.kepware_device.value or "",
                department_code=self.department_code.value or "",
                node_id_prefix=self.node_id_prefix.value or "",
                tag_prefix_length=whole_number(self.tag_prefix_length.value, 15),
                namespace_index=whole_number(self.namespace_index.value, 2),
            ),
            report_name=self.report_name.value or "",
        )

    async def show_help(self) -> None:
        await self.show_text_file(INSTRUCTIONS_PATH, self.help_menu_label or "Help")


def _text(label: str, default: str) -> ft.TextField:
    return ft.TextField(label=label, value=default, dense=True)


def _whole_number(label: str, default: int) -> ft.TextField:
    return ft.TextField(
        label=label,
        value=str(default),
        dense=True,
        keyboard_type=ft.KeyboardType.NUMBER,
        input_filter=ft.NumbersOnlyInputFilter(),
    )


def whole_number(text: str | None, default: int) -> int:
    try:
        return int(text or "")
    except ValueError:
        return default
