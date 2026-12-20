# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
FilePickerRow: "[ Label: path .................. ]  [Pick file]".

    self.csv_row = FilePickerRow("PI Builder CSV", ["csv"])
    layout = ft.Column([self.csv_row.control, ...])
    ...
    if self.csv_row.selected_path is None: ...

``control`` is the Flet control to put on the screen. The row itself is a
plain Python object, so it is easy to read and to test.

Cancelling the file dialog keeps the previous choice.
"""

from __future__ import annotations

import inspect
from collections.abc import Awaitable, Callable, Sequence
from pathlib import Path

import flet as ft

from m_wave.core.ui.theme import SPACING

# Called with the chosen path. May be a normal function or an async one.
FilePickedCallback = Callable[[Path], None | Awaitable[None]]


class FilePickerRow:
    def __init__(
        self,
        label_text: str,
        extensions: Sequence[str],  # without the dot, e.g. ["xlsx", "xlsm"]
        placeholder: str = "Select a file.",
        on_file_picked: FilePickedCallback | None = None,
        extra_buttons: Sequence[ft.Control] = (),
    ) -> None:
        self._extensions = list(extensions)
        self._on_file_picked = on_file_picked
        self._label_text = label_text
        self._file_picker: ft.FilePicker | None = None  # made on first click
        self.selected_path: Path | None = None

        self.path_field = ft.TextField(
            label=label_text,
            hint_text=placeholder,
            read_only=True,
            expand=True,
            dense=True,
        )
        self.pick_button = ft.OutlinedButton(
            "Pick file", icon=ft.Icons.FOLDER_OPEN, on_click=self._on_pick_clicked
        )
        self.control = ft.Row(
            [self.path_field, self.pick_button, *extra_buttons],
            spacing=SPACING,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )

    async def _on_pick_clicked(self, _event: ft.Event[ft.OutlinedButton]) -> None:
        if self._file_picker is None:
            # A FilePicker is a "service": creating it inside a handler
            # registers it with the current page. One per row is enough.
            self._file_picker = ft.FilePicker()
        files = await self._file_picker.pick_files(
            dialog_title=f"Select the {self._label_text}",
            file_type=ft.FilePickerFileType.CUSTOM,
            allowed_extensions=self._extensions,
        )
        if not files or not files[0].path:  # Cancel, or no local path (web)
            return
        chosen = Path(files[0].path)
        self.set_path(chosen)
        if self._on_file_picked is not None:
            result = self._on_file_picked(chosen)
            if inspect.isawaitable(result):
                await result

    def set_path(self, path: Path | None) -> None:
        self.selected_path = path
        self.path_field.value = str(path) if path is not None else ""

    @property
    def disabled(self) -> bool:
        return bool(self.pick_button.disabled)

    @disabled.setter
    def disabled(self, value: bool) -> None:
        self.pick_button.disabled = value
