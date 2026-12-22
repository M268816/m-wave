# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
MainWindow: everything on the Flet page that is not a WavePack. It owns:

    * the EventQueue, EventPump, TaskRunner and Dialogs shared by every WavePack
    * the app bar (Report options, Theme, Help, Exit)
    * which screen is showing: the launcher or the chosen WavePack view
    * the close guard: no closing while a task is running

Flet calls ``start_main_window(page)`` once the window exists. Unlike Tk there
is no ``mainloop()`` to call: ``ft.run`` owns the event loop, and our code runs
inside it as handlers and tasks.
"""

from __future__ import annotations

import os

import flet as ft

from m_wave.core.app_info import APP_FULL_NAME
from m_wave.core.debug_log import DebugLog
from m_wave.core.events import EventQueue, MessageLevel
from m_wave.core.json_files import JsonFileError
from m_wave.core.paths import AppPaths
from m_wave.core.preferences import PreferencesStore
from m_wave.core.task_runner import TaskRunner
from m_wave.core.ui.dialogs import Dialogs
from m_wave.core.ui.theme import (
    ACCENT_COLOURS,
    SPACING,
    ThemeChoice,
    accent_label,
    apply_theme,
    parse_theme,
)
from m_wave.core.ui.wavepack_view import WavePackView
from m_wave.core.wavepack import WavePackInfo, WavePackRegistry, WavePackServices
from m_wave.shell.about_dialog import build_about_dialog
from m_wave.shell.event_pump import EventPump
from m_wave.shell.launcher_view import WINDOW_SIZE as LAUNCHER_SIZE
from m_wave.shell.launcher_view import build_launcher

PREFERENCES_FILENAME = "user_preferences.json"
DEVELOPER_PACKS_ENV_VAR = "M_WAVE_DEV_PACKS"
WINDOW_ICON_NAME = "logo.ico"  # used by Windows for the title bar and taskbar


class MainWindow:
    def __init__(
        self, page: ft.Page, registry: WavePackRegistry, app_paths: AppPaths
    ) -> None:
        self.page = page
        self._registry = registry
        self._app_paths = app_paths
        self._debug = DebugLog()
        self.dialogs = Dialogs(page)

        self._preferences_store = PreferencesStore(
            app_paths.user_prefs_dir / PREFERENCES_FILENAME
        )
        preferences = self._preferences_store.load()
        self._theme = parse_theme(preferences.theme)

        event_queue = EventQueue()
        self.services = WavePackServices(
            event_queue=event_queue,
            task_runner=TaskRunner(event_queue),
            preferences=preferences,
            app_paths=app_paths,
            dialogs=self.dialogs,
        )
        self._event_pump = EventPump(
            page, event_queue, self.dialogs, get_active_view=lambda: self.active_view
        )
        self.active_view: WavePackView | None = None
        self._closing = False

    # ------------------------------------------------------------------
    # Start-up
    # ------------------------------------------------------------------
    async def start(self) -> None:
        page = self.page
        page.title = f"{APP_FULL_NAME} | Launcher"
        page.padding = SPACING * 2
        page.on_error = self._on_page_error
        icon_path = (self._app_paths.images_dir / WINDOW_ICON_NAME).resolve()
        if icon_path.exists():
            page.window.icon = os.path.abspath(icon_path)
        else:
            self._debug.warning("Window icon not found %s", icon_path)

        # The close guard: the window asks us (on_event CLOSE) instead of closing.
        page.window.prevent_close = True
        page.window.on_event = self._on_window_event

        apply_theme(page, self._theme)
        self._event_pump.start()
        self._show_launcher()
        await self._size_window(*LAUNCHER_SIZE)

        if self._preferences_store.load_problem:
            await self.dialogs.warning(
                self._preferences_store.load_problem, "Preferences reset"
            )

    async def _size_window(
        self, width: int, height: int, minimum: tuple[int, int] | None = None
    ) -> None:
        window = self.page.window
        window.width, window.height = width, height
        if minimum is not None:
            window.min_width, window.min_height = minimum
        self.page.update()
        await window.center()

    def _on_page_error(self, event: ft.Event[ft.Page]) -> None:
        # Flet already shows the error on the page; make sure it is logged too.
        self._debug.error("Unhandled error in a screen handler: %s", event.data)

    # ------------------------------------------------------------------
    # Screens
    # ------------------------------------------------------------------
    def _show_launcher(self) -> None:
        show_developer_packs = os.environ.get(DEVELOPER_PACKS_ENV_VAR) == "1"
        self.page.controls = [
            build_launcher(
                self._registry.available(show_developer_packs),
                on_wavepack_chosen=self._confirm_and_open,
            )
        ]
        self._build_app_bar()
        self.page.update()

    async def _confirm_and_open(self, pack: WavePackInfo) -> None:
        confirmed = await self.dialogs.ask(
            f"Start a session with:\n    {pack.name}\n\n"
            "You cannot change WavePacks without restarting. Continue?",
            title="Confirm session",
        )
        if confirmed:
            await self.open_wavepack(pack)

    async def open_wavepack(self, pack: WavePackInfo) -> None:
        try:
            view: WavePackView = pack.create_view(self.page, self.services)
            screen = view.build()
        except Exception as error:  # noqa: BLE001 - show it, keep the launcher open
            self._debug.error("Could not open %s", pack.name, error=error)
            await self.dialogs.error(
                f"{pack.name} could not be opened:\n\n{error}", "WavePack error"
            )
            return

        self.active_view = view
        self.page.controls = [screen]
        self.page.title = f"{APP_FULL_NAME} | {pack.name}"
        self._build_app_bar()
        await self._size_window(*view.window_size, minimum=view.minimum_size)
        self._debug.info("WavePack opened: %s", pack.name)
        view.did_open()
        self.page.update()

    # ------------------------------------------------------------------
    # The app bar (Flet's stand-in for the Tk menu bar)
    # ------------------------------------------------------------------
    def _build_app_bar(self) -> None:
        actions: list[ft.Control] = []
        if self.active_view is not None:
            actions.append(self._report_options_menu())
        actions += [
            self._theme_menu(),
            self._help_menu(),
            ft.IconButton(
                ft.Icons.EXIT_TO_APP, tooltip="Exit", on_click=self._on_exit_clicked
            ),
        ]
        title = self.page.title or APP_FULL_NAME
        self.page.appbar = ft.AppBar(
            title=ft.Text(title.replace(f"{APP_FULL_NAME} | ", ""), size=18),
            # leading=ft.Container(
            #     ft.Text("λ", size=22, weight=ft.FontWeight.BOLD),
            #     alignment=ft.Alignment.CENTER,
            # ),
            leading=ft.Image(src=str(self._app_paths.logo_ts_path)),
            bgcolor=ft.Colors.SURFACE_CONTAINER,
            actions=actions,
            actions_padding=ft.Padding.only(right=SPACING),
        )

    def _report_options_menu(self) -> ft.Control:
        preferences = self.services.preferences

        def toggle_timestamps(_event: ft.Event[ft.PopupMenuItem]) -> None:
            preferences.show_timestamps = not preferences.show_timestamps
            self._on_report_option_changed()

        def toggle_message_types(_event: ft.Event[ft.PopupMenuItem]) -> None:
            preferences.show_message_types = not preferences.show_message_types
            self._on_report_option_changed()

        return ft.PopupMenuButton(
            icon=ft.Icons.TUNE,
            tooltip="Report options",
            items=[
                ft.PopupMenuItem(
                    "Show timestamps",
                    checked=preferences.show_timestamps,
                    on_click=toggle_timestamps,
                ),
                ft.PopupMenuItem(
                    "Show message types",
                    checked=preferences.show_message_types,
                    on_click=toggle_message_types,
                ),
            ],
        )

    def _theme_menu(self) -> ft.Control:
        def choose(choice: ThemeChoice) -> None:
            self._theme = choice
            apply_theme(self.page, choice)
            self.services.preferences.theme = choice.preference_text
            self._save_preferences()
            self._build_app_bar()  # so the check marks move

        current = self._theme
        other_mode = "light" if current.is_dark else "dark"
        items = [
            ft.PopupMenuItem(
                "Dark mode",
                icon=ft.Icons.DARK_MODE,
                checked=current.is_dark,
                on_click=lambda _e: choose(ThemeChoice(current.accent, other_mode)),
            ),
            ft.PopupMenuItem(),  # an empty item is drawn as a divider
        ]
        for accent in ACCENT_COLOURS:
            items.append(
                ft.PopupMenuItem(
                    accent_label(accent),
                    icon=ft.Icon(ft.Icons.CIRCLE, color=ACCENT_COLOURS[accent]),
                    checked=accent == current.accent,
                    on_click=lambda _e, accent=accent: choose(
                        ThemeChoice(accent, current.mode)
                    ),
                )
            )
        return ft.PopupMenuButton(
            icon=ft.Icons.PALETTE_OUTLINED, tooltip="Theme", items=items
        )

    def _help_menu(self) -> ft.Control:
        items: list[ft.PopupMenuItem] = []
        view = self.active_view
        if view is not None and view.help_menu_label:
            items += [
                ft.PopupMenuItem(
                    view.help_menu_label,
                    icon=ft.Icons.MENU_BOOK,
                    on_click=self._on_help_clicked,
                ),
                ft.PopupMenuItem(),
            ]
        items.append(
            ft.PopupMenuItem(
                "About", icon=ft.Icons.INFO_OUTLINE, on_click=self._on_about_clicked
            )
        )
        return ft.PopupMenuButton(
            icon=ft.Icons.HELP_OUTLINE, tooltip="Help", items=items
        )

    async def _on_help_clicked(self, _event: ft.Event[ft.PopupMenuItem]) -> None:
        if self.active_view is not None:
            await self.active_view.show_help()

    async def _on_about_clicked(self, _event: ft.Event[ft.PopupMenuItem]) -> None:
        await self.dialogs.show_custom(
            build_about_dialog(self.page, self._app_paths.logo_ts_path)
        )

    def _on_report_option_changed(self) -> None:
        self._save_preferences()
        self._build_app_bar()
        if self.active_view is not None:
            self.active_view.on_preferences_changed()

    def _save_preferences(self) -> None:
        try:
            self._preferences_store.save(self.services.preferences)
        except JsonFileError as error:
            self.dialogs.show_soon(
                MessageLevel.WARNING,
                f"The change applies to this session but could not be saved:\n{error}",
                "Preferences not saved",
            )

    # ------------------------------------------------------------------
    # Closing
    # ------------------------------------------------------------------
    async def _on_window_event(self, event: ft.WindowEvent) -> None:
        if event.type == ft.WindowEventType.CLOSE:
            await self.request_close()

    async def _on_exit_clicked(self, _event: ft.Event[ft.IconButton]) -> None:
        await self.request_close()

    async def request_close(self) -> None:
        if self._closing:
            return
        task_runner = self.services.task_runner
        if task_runner.is_busy:
            await self.dialogs.warning(
                f"'{task_runner.running_task_name}' is still running.\n\n"
                "Please wait for it to finish before closing M-WAVE.",
                "Still working",
            )
            return

        if self.active_view is not None:
            if not await self.dialogs.ask("Close M-WAVE?", title="Confirm exit"):
                return
            try:
                self.active_view.before_close()
            except Exception as error:  # noqa: BLE001 - never block closing
                self._debug.error("before_close failed", error=error)

        self._closing = True
        self._event_pump.stop()
        self.services.event_queue.close()
        await self.page.window.destroy()
