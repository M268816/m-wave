# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
Message boxes for the Flet screens. Event loop (UI side) only.

In Tk a message box BLOCKED: the code after ``Messagebox.show_info(...)`` ran
only when the user clicked OK, and Tk ran a nested event loop meanwhile. Flet
dialogs never block. Instead every method here is ``async`` and you ``await``
it:

    async def _on_close_clicked(self, _event):
        if await self.dialogs.ask("Close M-WAVE?"):
            ...

``await`` pauses only THIS handler. The rest of the app (journal lines,
progress, other buttons) keeps running while the dialog is open.

Only one dialog is shown at a time (an ``asyncio.Lock``); the next one waits
its turn. From plain (non-async) code use ``show_soon``, which queues the
dialog and returns immediately.

Worker threads never call this: they use the Notifier, whose events the
EventPump turns into these same dialogs.
"""

from __future__ import annotations

import asyncio
from typing import Any

import flet as ft

from m_wave.core.events import MessageLevel

_LEVEL_ICONS = {
    MessageLevel.INFO: (ft.Icons.INFO_OUTLINE, ft.Colors.PRIMARY),
    MessageLevel.WARNING: (ft.Icons.WARNING_AMBER_ROUNDED, ft.Colors.AMBER),
    MessageLevel.ERROR: (ft.Icons.ERROR_OUTLINE, ft.Colors.ERROR),
}

ICON_SIZE = 32
TITLE_SIZE = 20
CONTENT_SIZE = 16
BUTTON_TEXT_SIZE = 14


class Dialogs:
    def __init__(self, page: ft.Page) -> None:
        self._page = page
        self._one_at_a_time = asyncio.Lock()
        self._open_answer: asyncio.Future[Any] | None = None
        self._open_default: Any = None

    # ------------------------------------------------------------------
    # Awaitable dialogs
    # ------------------------------------------------------------------
    async def info(self, text: str, title: str = "Information") -> None:
        await self.message(MessageLevel.INFO, text, title)

    async def warning(self, text: str, title: str = "Warning") -> None:
        await self.message(MessageLevel.WARNING, text, title)

    async def error(self, text: str, title: str = "Error") -> None:
        await self.message(MessageLevel.ERROR, text, title)

    async def message(self, level: MessageLevel, text: str, title: str) -> None:
        icon, colour = _LEVEL_ICONS[level]
        await self._show(
            title,
            text,
            ft.Icon(icon, color=colour, size=ICON_SIZE),
            buttons=[("OK", None, True)],
            default=None,
        )

    async def ask(
        self,
        text: str,
        title: str = "Please confirm",
        yes_text: str = "Yes",
        no_text: str = "No",
    ) -> bool:
        """True when the user clicks ``yes_text``. Closing the dialog means No."""
        answer = await self._show(
            title,
            text,
            ft.Icon(ft.Icons.HELP_OUTLINE, color=ft.Colors.PRIMARY, size=ICON_SIZE),
            buttons=[(no_text, False, False), (yes_text, True, True)],
            default=False,
        )
        return bool(answer)

    async def show_custom(self, dialog: ft.AlertDialog) -> None:
        """Show a dialog you built yourself (e.g. About), waiting its turn."""
        async with self._one_at_a_time:
            closed = asyncio.get_running_loop().create_future()
            dialog.on_dismiss = lambda _e: closed.done() or closed.set_result(None)
            self._open_answer, self._open_default = closed, None
            self._page.show_dialog(dialog)
            try:
                await closed
            finally:
                self._open_answer = None

    # ------------------------------------------------------------------
    # Fire and forget, for code that is not async
    # ------------------------------------------------------------------
    def show_soon(self, level: MessageLevel, text: str, title: str) -> None:
        """Queue a message dialog and return at once (any thread)."""
        self._page.run_task(self.message, level, text, title)

    def close_open_dialog(self) -> None:
        """Used when the window closes: the open dialog answers its default."""
        answer = self._open_answer
        if answer is not None and not answer.done():
            answer.set_result(self._open_default)

    # ------------------------------------------------------------------
    # The one place a dialog is built and shown
    # ------------------------------------------------------------------
    async def _show(
        self,
        title: str,
        text: str,
        icon: ft.Control,
        buttons: list[tuple[str, Any, bool]],  # (label, value, is_primary)
        default: Any,
    ) -> Any:
        async with self._one_at_a_time:
            answer: asyncio.Future[Any] = asyncio.get_running_loop().create_future()

            def choose(value: Any) -> None:
                if not answer.done():
                    answer.set_result(value)
                dialog.open = False
                dialog.update()

            dialog = ft.AlertDialog(
                modal=True,
                icon=icon,
                title=ft.Text(title, size=TITLE_SIZE),
                content=ft.Text(text, selectable=True, size=CONTENT_SIZE),
                scrollable=True,
                actions=[
                    (ft.FilledButton if primary else ft.TextButton)(
                        ft.Text(label, size=BUTTON_TEXT_SIZE),
                        on_click=lambda _e, value=value: choose(value),
                    )
                    for label, value, primary in buttons
                ],
                actions_alignment=ft.MainAxisAlignment.END,
                # Escape / closing the dialog some other way gives the default.
                on_dismiss=lambda _e: answer.done() or answer.set_result(default),
            )
            self._open_answer, self._open_default = answer, default
            self._page.show_dialog(dialog)
            try:
                return await answer
            finally:
                self._open_answer = None
