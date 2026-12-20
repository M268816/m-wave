"""
The Flet EventPump, tested without a window: a fake page counts updates and
fake dialogs answer questions. Each test runs its own asyncio loop.
"""

import asyncio
import threading
from datetime import datetime

from m_wave.core.events import (
    CallbackEvent,
    EventQueue,
    LogLineEvent,
    MessageEvent,
    MessageLevel,
    ProgressEvent,
)
from m_wave.core.notifier import Notifier
from m_wave.shell.event_pump import EventPump


class FakePage:
    def __init__(self):
        self.update_count = 0

    def update(self):
        self.update_count += 1


class FakeView:
    def __init__(self):
        self.lines = []
        self.progress = []

    def show_log_line(self, event):
        self.lines.append(event.lines[0])

    def show_progress(self, event):
        self.progress.append(event.message)


class FakeDialogs:
    def __init__(self, answer=True):
        self.answer = answer
        self.messages = []
        self.questions = []

    async def message(self, level, text, title):
        self.messages.append((level, text))

    async def ask(self, text, title, yes_text, no_text):
        self.questions.append(text)
        return self.answer

    def close_open_dialog(self):
        pass


def _line(text):
    return LogLineEvent(datetime.now(), "INFO", (text,))


def _make_pump(dialogs=None):
    queue, page, view = EventQueue(), FakePage(), FakeView()
    pump = EventPump(page, queue, dialogs or FakeDialogs(), lambda: view)
    return queue, page, view, pump


async def _settle():
    for _ in range(5):
        await asyncio.sleep(0.01)


def test_a_batch_of_events_updates_the_page_once():
    async def scenario():
        queue, page, view, pump = _make_pump()
        pump.start()
        for number in range(3):
            queue.post(_line(f"line {number}"))
        queue.post(ProgressEvent("Reading..."))
        await _settle()
        pump.stop()
        return page, view

    page, view = asyncio.run(scenario())
    assert view.lines == ["line 0", "line 1", "line 2"]
    assert view.progress == ["Reading..."]
    assert page.update_count == 1


def test_events_from_a_worker_thread_wake_the_pump():
    async def scenario():
        queue, _page, view, pump = _make_pump()
        pump.start()
        await _settle()
        worker = threading.Thread(target=lambda: queue.post(_line("from worker")))
        worker.start()
        worker.join()
        await _settle()
        pump.stop()
        return view

    assert asyncio.run(scenario()).lines == ["from worker"]


def test_callbacks_run_on_the_event_loop_thread():
    seen = []

    async def scenario():
        queue, _page, _view, pump = _make_pump()
        pump.start()
        queue.post(CallbackEvent(lambda: seen.append(threading.current_thread())))
        await _settle()
        pump.stop()

    asyncio.run(scenario())
    assert seen == [threading.main_thread()]


def test_messages_become_dialogs():
    dialogs = FakeDialogs()

    async def scenario():
        queue, _page, _view, pump = _make_pump(dialogs)
        pump.start()
        queue.post(MessageEvent(MessageLevel.WARNING, "Careful", "Hidden sheets"))
        await _settle()
        pump.stop()

    asyncio.run(scenario())
    assert dialogs.messages == [(MessageLevel.WARNING, "Hidden sheets")]


def test_a_worker_question_gets_the_dialog_answer():
    dialogs = FakeDialogs(answer=True)
    answers = []

    async def scenario():
        queue, _page, _view, pump = _make_pump(dialogs)
        pump.start()
        notifier = Notifier(queue)  # made on this (event loop) thread
        worker = threading.Thread(
            target=lambda: answers.append(notifier.ask("Continue?", timeout_seconds=5))
        )
        worker.start()
        while worker.is_alive():
            await asyncio.sleep(0.01)
        pump.stop()

    asyncio.run(scenario())
    assert dialogs.questions == ["Continue?"]
    assert answers == [True]


def test_after_stop_nothing_is_handled():
    async def scenario():
        queue, _page, view, pump = _make_pump()
        pump.start()
        await _settle()
        pump.stop()
        queue.post(_line("too late"))
        await _settle()
        return view

    assert asyncio.run(scenario()).lines == []
