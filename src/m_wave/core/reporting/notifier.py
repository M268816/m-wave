# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
Notifier: pop-ups and yes/no questions for the user of the app.
This is the only reporting file that knows about Tk dialogs.

    notifier.info("Processing finished.")
    notifier.warning("The file has hidden sheets.")
    if notifier.ask("Headers differ. Continue anyway?"):
        ...

Safe to call from the worker thread
-----------------------------------
Tk dialogs must be opened on the main thread. When the worker thread calls a
Notifier method, the pop-up is put in a waiting line (a queue) and the main
thread opens it. Pop-ups are shown one at a time, in the order they were asked
for, so they never stack on top of each other.

``ask()`` from the worker thread waits until the user has clicked a button.

What gets recorded
------------------
    * Every pop-up and question  -> DebugLog
    * Every question and answer  -> Journal (reviewers can see what was decided)
    * Plain pop-ups are NOT copied to the Journal. If a message matters to the
      reviewer, also write it with ``journal.info/warning/error``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import ttkbootstrap as tkb

    from m_wave.core.reporting.journal import Journal


# stdlib
import threading
from collections.abc import Callable
from queue import Empty, SimpleQueue
from typing import Any

# third party
from ttkbootstrap.dialogs import Messagebox

# local
from m_wave.core.reporting.debug_log import DebugLog

# notifier type designations
# Reminder = Callable[[arg_type_1, arg_type_2], return_type]
NotificationScheduler = Callable[
    [Callable[[], None]],  # callback with no return
    bool,  # did the dispatcher accept it
]
DialogFunction = Callable[..., Any]
DialogOnClose = Callable[[Any], None]


@dataclass(frozen=True)
class PendingNotificationDialog:
    dialog: DialogFunction
    message: str
    title: str
    on_close: DialogOnClose | None


class Notifier:
    def __init__(
        self,
        window: tkb.Window | None,
        journal: Journal,
        notification_scheduler: NotificationScheduler | None = None,
    ) -> None:
        if window is not None and notification_scheduler is None:
            raise ValueError(
                "A GUI Notifier requires a main-thread callback scheduler."
            )

        self.window = window
        self.journal = journal
        self._ui_scheduler = notification_scheduler
        self._debug = DebugLog()

        # Pop-ups wait queue: (dialog function, message, title, callback)
        self._waiting: SimpleQueue[PendingNotificationDialog] = SimpleQueue()
        self._showing = False
        self._closed = False
        self._lock = threading.Lock()

    def _schedule_next_dialog(self) -> None:
        """
        Aaks the dispatcher to run the dialog pump on the main thread.
        """
        scheduler = self._ui_scheduler
        if scheduler is None or not scheduler(self._show_next):
            # The dispatcher is closed or cannot accept work.
            self.close()

    def _queue(
        self,
        pending_notification: PendingNotificationDialog,
    ) -> None:
        """Add a pop-up to the wait queue. Safe from any thread."""
        if self.window is None:
            if pending_notification.on_close is not None:
                pending_notification.on_close(None)
            return

        schedule = False
        already_closed = False

        with self._lock:
            if self._closed:
                already_closed = True
            else:
                self._waiting.put(pending_notification)

                if not self._showing:
                    self._showing = True
                    schedule = True

        if already_closed:
            if pending_notification.on_close is not None:
                pending_notification.on_close(None)
            return

        if schedule:
            self._schedule_next_dialog()

    def _show_next(self) -> None:
        """Runs on the main thread. Shows one pop-up, then moves to the next."""
        with self._lock:
            if self._closed:
                self._showing = False
                return
            try:
                pending_notification = self._waiting.get_nowait()
            except Empty:
                self._showing = False
                return

        window = self.window
        if window is None:
            if pending_notification.on_close is not None:
                pending_notification.on_close(None)
            return

        clicked = None
        try:
            clicked = pending_notification.dialog(
                pending_notification.message,
                title=pending_notification.title,
                parent=window,
            )
        except Exception as error:
            self._debug.error(
                "Popup '%s' could not be shown",
                pending_notification.title,
                error=error,
            )
        finally:
            if pending_notification.on_close is not None:
                pending_notification.on_close(clicked)

        with self._lock:
            if self._closed:
                self._showing = False
                return
            more_waiting = not self._waiting.empty()
            if not more_waiting:
                self._showing = False

        if more_waiting:
            self._schedule_next_dialog()

    def info(self, msg: str, title: str = "You should know...") -> None:
        """
        Show an informational modal.
        """
        self._debug.info("Pop-up (info): %s", msg, caller_depth=2)
        self._queue(
            PendingNotificationDialog(
                dialog=Messagebox.show_info, message=msg, title=title, on_close=None
            )
        )

    def warning(self, msg: str, title: str = "Warning!") -> None:
        """
        Show a warning modal.
        """
        self._debug.warning("Pop-up (warning): %s", msg, caller_depth=2)
        self._queue(
            PendingNotificationDialog(
                dialog=Messagebox.show_warning, message=msg, title=title, on_close=None
            )
        )

    def error(self, msg: str, title: str = "An error has occurred!") -> None:
        """
        Show an error modal.
        """
        self._debug.error("Pop-up (error): %s", msg, caller_depth=2)
        self._queue(
            PendingNotificationDialog(
                dialog=Messagebox.show_error, message=msg, title=title, on_close=None
            )
        )

    def ask(
        self,
        msg: str,
        title: str = "Input needed",
        yes_text: str = "Yes",
        no_text: str = "No",
        default: bool = False,
    ) -> bool:
        """
        Ask a yes/no question and wait for the answer.

        Returns True if the user clicked ``yes_text``. If there is no window
        (for example in a test), returns ``default`` without asking.
        The question and the answer are written to the Journal.
        """
        self.journal.question(f"{msg}  [{yes_text} / {no_text}]")

        def show_question(message: str, title: str, parent: Any) -> Any:
            return Messagebox.show_question(
                message,
                title=title,
                parent=parent,
                buttons=[f"{no_text}:secondary", f"{yes_text}:primary"],
            )

        if self.window is None:
            clicked = yes_text if default else no_text
            self._debug.warning("No window to ask '%s'. Using '%s'.", msg, clicked)

        elif threading.current_thread() is threading.main_thread():
            # Already on the main thread: just show it.
            clicked = show_question(msg, title, self.window)

        else:
            # Worker thread: hand the question to the main thread and wait.
            answered = threading.Event()
            result: dict[str, Any] = {}

            def on_answer(value: Any) -> None:
                result["clicked"] = value
                answered.set()

            self._queue(
                PendingNotificationDialog(
                    dialog=show_question, message=msg, title=title, on_close=on_answer
                )
            )

            answered.wait()
            clicked = result.get("clicked")

        said_yes = str(clicked).strip().lower() == yes_text.strip().lower()
        self.journal.answer(yes_text if said_yes else no_text)
        return said_yes
