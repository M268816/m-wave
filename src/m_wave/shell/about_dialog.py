# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""Help > About."""

from __future__ import annotations

from pathlib import Path

import flet as ft

from m_wave.core.app_info import APP_FULL_NAME, APP_VERSION
from m_wave.core.ui.theme import SPACING

COPYRIGHT_TEXT = (
    "Copyright 2026\n"
    "Merck KGaA, Darmstadt Germany and/or its affiliates.\n"
    "All rights reserved"
)
AUTHOR_TEXT = (
    "Authored by:\nRaymond Comeau\nMilliporeSigma Data Systems Technician\nJaffrey, NH"
)
LOGO_SIZE = 96


def build_about_dialog(page: ft.Page, logo_path: Path) -> ft.AlertDialog:
    parts: list[ft.Control] = []
    if logo_path.exists():
        # Passing the bytes works the same from source and from the exe.
        parts.append(
            ft.Image(src=logo_path.read_bytes(), width=LOGO_SIZE, height=LOGO_SIZE)
        )
    parts += [
        ft.Text(
            APP_FULL_NAME, weight=ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER
        ),
        ft.Text(f"Version {APP_VERSION}", text_align=ft.TextAlign.CENTER),
        ft.Divider(),
        ft.Text(COPYRIGHT_TEXT, size=12, text_align=ft.TextAlign.CENTER),
        ft.Divider(),
        ft.Text(AUTHOR_TEXT, size=12, text_align=ft.TextAlign.CENTER),
    ]
    return ft.AlertDialog(
        title=ft.Text("About", text_align=ft.TextAlign.CENTER),
        content=ft.Column(
            parts,
            tight=True,
            spacing=SPACING,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        actions=[ft.TextButton("Close", on_click=lambda _e: page.pop_dialog())],
        actions_alignment=ft.MainAxisAlignment.CENTER,
    )
