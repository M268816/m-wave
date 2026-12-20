# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
The launcher: the first screen. One card per available WavePack.

The user picks one WavePack per session; switching means restarting the app.
That keeps each session's reports tied to one validated tool.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

import flet as ft

from m_wave.core.ui.theme import SPACING
from m_wave.core.wavepack import WavePackInfo

WINDOW_SIZE = (720, 640)


def build_launcher(
    wavepacks: list[WavePackInfo],
    on_wavepack_chosen: Callable[[WavePackInfo], Awaitable[None]],
) -> ft.Control:
    def card_for(pack: WavePackInfo) -> ft.Control:
        async def open_clicked(_event: ft.Event[ft.Button]) -> None:
            await on_wavepack_chosen(pack)

        badge = (
            [ft.Chip(label=ft.Text("Developer only"), disabled=True)]
            if pack.developer_only
            else []
        )
        title_row: list[ft.Control] = [
            ft.Text(pack.name, size=16, weight=ft.FontWeight.BOLD),
            *badge,
        ]
        text_column = ft.Column(
            [
                ft.Row(title_row, spacing=SPACING),
                ft.Text(pack.description, color=ft.Colors.ON_SURFACE_VARIANT),
            ],
            expand=True,
            spacing=SPACING // 2,
        )
        open_button = ft.FilledButton(
            "Open", icon=ft.Icons.ARROW_FORWARD, on_click=open_clicked
        )
        card_row: list[ft.Control] = [text_column, open_button]
        return ft.Card(
            content=ft.Container(
                padding=SPACING * 2,
                content=ft.Row(card_row, spacing=SPACING * 2),
            )
        )

    cards: list[ft.Control] = [card_for(pack) for pack in wavepacks] or [
        ft.Text("No WavePacks are installed.")
    ]
    return ft.Column(
        [
            ft.Text("Select a session type", size=26, weight=ft.FontWeight.BOLD),
            ft.Text(
                "Your session is locked to the WavePack you choose. "
                "Restart M-WAVE to change WavePacks.",
                color=ft.Colors.ON_SURFACE_VARIANT,
            ),
            ft.Divider(),
            ft.ListView(cards, expand=True, spacing=SPACING),
        ],
        expand=True,
        spacing=SPACING,
    )
