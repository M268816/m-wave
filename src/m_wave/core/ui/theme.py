# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
Spacing, fonts and themes shared by every screen.

A Flet (Material 3) theme is built from two choices:

    * an accent colour (the "seed"): Flet works out every other colour from it
    * light or dark mode

The saved preference is one string, "<accent>-<mode>", for example
"teal-dark". Theme names saved by the Tk versions (for example "nord-dark")
still load: the "-dark" / "-light" part is kept and the accent falls back to
the default.
"""

from __future__ import annotations

from dataclasses import dataclass

import flet as ft

from m_wave.core.preferences import DEFAULT_THEME

SPACING = 8  # the one gap used between controls
JOURNAL_TEXT_SIZE = 13
# The journal draws boxes with characters, so it needs a fixed-width font.
# Consolas ships with Windows; the fallbacks cover macOS and Linux.
JOURNAL_TEXT_STYLE = ft.TextStyle(
    font_family="Consolas",
    font_family_fallback=["Menlo", "DejaVu Sans Mono", "Liberation Mono", "monospace"],
    size=JOURNAL_TEXT_SIZE,
)

# Accent name -> Flet colour. The order is the order in the Theme menu.
ACCENT_COLOURS: dict[str, str] = {
    "indigo": ft.Colors.INDIGO,
    "blue": ft.Colors.BLUE,
    "teal": ft.Colors.TEAL,
    "green": ft.Colors.GREEN,
    "amber": ft.Colors.AMBER,
    "deep-orange": ft.Colors.DEEP_ORANGE,
    "pink": ft.Colors.PINK,
    "deep-purple": ft.Colors.DEEP_PURPLE,
    "blue-grey": ft.Colors.BLUE_GREY,
}
DEFAULT_ACCENT = "indigo"
MODES = ("light", "dark")


@dataclass(frozen=True)
class ThemeChoice:
    accent: str  # a key of ACCENT_COLOURS
    mode: str  # "light" or "dark"

    @property
    def preference_text(self) -> str:
        return f"{self.accent}-{self.mode}"

    @property
    def is_dark(self) -> bool:
        return self.mode == "dark"


def parse_theme(text: str | None) -> ThemeChoice:
    """Turn a saved theme string into a ThemeChoice. Never raises."""
    text = (text or DEFAULT_THEME).strip().lower()
    accent, _, mode = text.rpartition("-")
    if mode not in MODES:  # no "-light" / "-dark" at the end
        accent, mode = text, "light"
    if accent not in ACCENT_COLOURS:  # e.g. an old ttkbootstrap name
        accent = DEFAULT_ACCENT
    return ThemeChoice(accent, mode)


def apply_theme(page: ft.Page, choice: ThemeChoice) -> None:
    """Set the page's colours. The caller updates the page afterwards."""
    seed = ACCENT_COLOURS[choice.accent]
    page.theme = ft.Theme(color_scheme_seed=seed)
    page.dark_theme = ft.Theme(color_scheme_seed=seed)
    page.theme_mode = ft.ThemeMode.DARK if choice.is_dark else ft.ThemeMode.LIGHT


def accent_label(accent: str) -> str:
    """'deep-orange' -> 'Deep orange', for menus."""
    return accent.replace("-", " ").capitalize()


def section(title: str, *controls: ft.Control, expand: bool = False) -> ft.Card:
    """A titled card: the Flet stand-in for a Tk Labelframe."""
    return ft.Card(
        expand=expand,
        content=ft.Container(
            padding=SPACING * 2,
            expand=expand,
            content=ft.Column(
                [ft.Text(title, weight=ft.FontWeight.BOLD), *controls],
                spacing=SPACING,
                expand=expand,
            ),
        ),
    )
