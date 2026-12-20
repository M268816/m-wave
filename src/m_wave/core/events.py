# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
Events: the ONLY way a worker thread talks to the screen.

Screen controls may only be changed from the UI side (in the Flet version:
the asyncio event loop that runs every button handler). So a worker never
touches a control. It puts a small event object on the EventQueue, and the
shell's EventPump takes events off the queue on the event loop and acts on
them:

    worker thread                         event loop (EventPump, woken on post)
    -------------                         -------------------------------------
    journal.info("...")      -> LogLineEvent   -> view.show_log_line(event)
    notifier.progress("...") -> ProgressEvent  -> view.show_progress(event)
    notifier.warning("...")  -> MessageEvent   -> a pop-up
    notifier.ask("...")      -> QuestionEvent  -> a yes/no pop-up; the answer
                                                  goes back to the waiting worker
    task finished            -> CallbackEvent  -> on_done(result) runs on UI thread

Nothing in this file imports a GUI toolkit, so all of it can be tested.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from queue import Empty, SimpleQueue
from typing import Any


class AppEvent:
    """Base class for everything that can go on the EventQueue."""


@dataclass(frozen=True)
class LogLineEvent(AppEvent):
    """One journal entry. ``lines`` has more than one item for boxed titles."""

    time: datetime
    level: str  # INFO, WARNING, ERROR, QUESTION, ANSWER
    lines: tuple[str, ...]


@dataclass(frozen=True)
class ProgressEvent(AppEvent):
    """What the worker is doing now. ``percent`` is None when unknown."""

    message: str
    percent: float | None = None


class MessageLevel(str, Enum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


@dataclass(frozen=True)
class MessageEvent(AppEvent):
    """A pop-up with an OK button. The worker does not wait for it."""

    level: MessageLevel
    title: str
    text: str


@dataclass(eq=False)  # compared by identity, so it can live in a set
class QuestionEvent(AppEvent):
    """
    A yes/no question. The worker that asked waits in ``wait_for_answer``
    until the UI thread calls ``give_answer``.
    """

    title: str
    text: str
    yes_text: str = "Yes"
    no_text: str = "No"
    answer: bool | None = None
    _answered: threading.Event = field(default_factory=threading.Event, repr=False)

    def give_answer(self, answer: bool | None) -> None:
        """UI thread (or shutdown). ``None`` means "no answer was given"."""
        if not self._answered.is_set():
            self.answer = answer
            self._answered.set()

    def wait_for_answer(self, timeout_seconds: float | None) -> bool | None:
        self._answered.wait(timeout_seconds)
        return self.answer


@dataclass(frozen=True)
class CallbackEvent(AppEvent):
    """Run ``callback(*args)`` on the UI thread. Used when a task finishes."""

    callback: Callable[..., Any]
    args: tuple[Any, ...] = ()


class EventQueue:
    """
    A thread-safe queue of AppEvents. Any thread may ``post``; only the UI
    thread should ``take_waiting_events``.

    ``close()`` is called when the window closes. After that ``post`` returns
    False and every unanswered question is answered with ``None`` so no worker
    can wait forever.

    ``set_wake_up(callback)`` lets the screen ask to be told "something new
    arrived" instead of checking the queue on a timer. The callback runs on the
    POSTING thread, so it must only do something thread-safe (the Flet shell
    uses ``loop.call_soon_threadsafe``).
    """

    def __init__(self) -> None:
        self._queue: SimpleQueue[AppEvent] = SimpleQueue()
        self._lock = threading.Lock()
        self._closed = False
        self._open_questions: set[QuestionEvent] = set()
        self._wake_up: Callable[[], None] | None = None

    def set_wake_up(self, callback: Callable[[], None] | None) -> None:
        """Call ``callback()`` after every successful ``post`` (any thread)."""
        self._wake_up = callback

    @property
    def is_closed(self) -> bool:
        return self._closed

    def post(self, event: AppEvent) -> bool:
        """Add an event. Returns False (and drops it) once the queue is closed."""
        with self._lock:
            if self._closed:
                return False
            if isinstance(event, QuestionEvent):
                self._open_questions.add(event)
            self._queue.put(event)
        # Outside the lock: the callback may take its own locks.
        wake_up = self._wake_up
        if wake_up is not None:
            wake_up()
        return True

    def question_finished(self, question: QuestionEvent) -> None:
        with self._lock:
            self._open_questions.discard(question)

    def take_waiting_events(self, limit: int = 500) -> list[AppEvent]:
        """Remove and return up to ``limit`` events, oldest first."""
        events: list[AppEvent] = []
        for _ in range(limit):
            try:
                events.append(self._queue.get_nowait())
            except Empty:
                break
        return events

    def close(self) -> None:
        with self._lock:
            self._closed = True
            open_questions, self._open_questions = self._open_questions, set()
        for question in open_questions:
            question.give_answer(None)
