# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
EventPump: the one loop that moves events from worker threads onto the screen.

It is an asyncio task on Flet's event loop. It sleeps until the EventQueue
says "something new arrived" (no 50 ms timer like the Tk version), then takes
every waiting event and hands each one to the right place:

    LogLineEvent   -> active_view.show_log_line(event)
    ProgressEvent  -> active_view.show_progress(event)
    CallbackEvent  -> event.callback(*event.args)
    MessageEvent   -> an OK dialog          (its own small task)
    QuestionEvent  -> a Yes/No dialog; the answer goes back to the waiting worker

After each batch it calls ``page.update()`` ONCE, so a run that writes 1,000
journal lines does not redraw the window 1,000 times.

Dialogs run as separate tasks, so the journal keeps scrolling while one is
open. ``Dialogs`` shows them one at a time, in the order they arrived.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any

import flet as ft

from m_wave.core.debug_log import DebugLog
from m_wave.core.events import (
    AppEvent,
    CallbackEvent,
    EventQueue,
    LogLineEvent,
    MessageEvent,
    ProgressEvent,
    QuestionEvent,
)
from m_wave.core.ui.dialogs import Dialogs

EVENTS_PER_BATCH = 500


class EventPump:
    def __init__(
        self,
        page: ft.Page,
        event_queue: EventQueue,
        dialogs: Dialogs,
        get_active_view: Callable[[], Any],
    ) -> None:
        self._page = page
        self._event_queue = event_queue
        self._dialogs = dialogs
        self._get_active_view = get_active_view
        self._debug = DebugLog()
        self._stopped = False
        self._new_events = asyncio.Event()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._pump_task: asyncio.Task[None] | None = None
        # asyncio keeps only weak references to tasks; hold the dialog tasks
        # here until they finish, or they could vanish mid-dialog.
        self._dialog_tasks: set[asyncio.Task[None]] = set()

    def start(self) -> None:
        """Call from the event loop (e.g. the async Flet main)."""
        self._loop = asyncio.get_running_loop()
        self._event_queue.set_wake_up(self._wake_up_from_any_thread)
        self._pump_task = self._loop.create_task(self._run())
        self._new_events.set()  # handle anything posted before start

    def stop(self) -> None:
        self._stopped = True
        self._event_queue.set_wake_up(None)
        self._new_events.set()  # let _run see _stopped and finish
        self._dialogs.close_open_dialog()

    def _wake_up_from_any_thread(self) -> None:
        """Runs on the POSTING thread: only thread-safe calls allowed here."""
        loop = self._loop
        if loop is None or self._new_events.is_set():
            return  # already awake; the pump clears the flag BEFORE it drains
        try:
            loop.call_soon_threadsafe(self._new_events.set)
        except RuntimeError:
            pass  # the loop is closed: the app is shutting down

    async def _run(self) -> None:
        while not self._stopped:
            await self._new_events.wait()
            if self._stopped:
                break
            self._new_events.clear()
            events = self._event_queue.take_waiting_events(EVENTS_PER_BATCH)
            for event in events:
                try:
                    self._handle(event)
                except Exception as error:  # noqa: BLE001 - one bad event must not stop the pump
                    self._debug.error("Could not handle %r", event, error=error)
            if events:
                self._page.update()
            if len(events) == EVENTS_PER_BATCH:
                self._new_events.set()  # more are waiting: go round again

    def _handle(self, event: AppEvent) -> None:
        view = self._get_active_view()
        if isinstance(event, LogLineEvent):
            if view is not None:
                view.show_log_line(event)
        elif isinstance(event, ProgressEvent):
            if view is not None:
                view.show_progress(event)
        elif isinstance(event, CallbackEvent):
            event.callback(*event.args)
        elif isinstance(event, MessageEvent):
            self._start_dialog_task(
                self._dialogs.message(event.level, event.text, event.title)
            )
        elif isinstance(event, QuestionEvent):
            self._start_dialog_task(self._answer(event))
        else:
            self._debug.warning("Unknown event type: %r", event)

    def _start_dialog_task(self, coroutine: Any) -> None:
        task = asyncio.get_running_loop().create_task(coroutine)
        self._dialog_tasks.add(task)
        task.add_done_callback(self._dialog_tasks.discard)

    async def _answer(self, question: QuestionEvent) -> None:
        answer: bool | None = None
        try:
            if not self._stopped:
                answer = await self._dialogs.ask(
                    question.text, question.title, question.yes_text, question.no_text
                )
        finally:
            # Always answer, even on an error: the worker is waiting.
            question.give_answer(answer)
