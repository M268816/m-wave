"""The event queue, worker questions and the task runner, without a display."""

import threading
import time

from m_wave.core.events import CallbackEvent, EventQueue, ProgressEvent, QuestionEvent
from m_wave.core.notifier import Notifier
from m_wave.core.task_runner import TaskRunner


def run_callbacks(queue: EventQueue, timeout: float = 5.0) -> list:
    """Act as the UI thread: drain the queue and run callbacks until one ran."""
    seen = []
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        for event in queue.take_waiting_events():
            seen.append(event)
            if isinstance(event, CallbackEvent):
                event.callback(*event.args)
                return seen
        time.sleep(0.01)
    raise AssertionError("no callback arrived")


def test_events_come_out_in_order():
    queue = EventQueue()
    for number in range(3):
        queue.post(ProgressEvent(f"step {number}"))
    assert [e.message for e in queue.take_waiting_events()] == [
        "step 0",
        "step 1",
        "step 2",
    ]


def test_closing_the_queue_answers_open_questions_and_drops_new_events():
    queue = EventQueue()
    question = QuestionEvent("Title", "Continue?")
    queue.post(question)
    queue.close()
    assert question.wait_for_answer(0.1) is None
    assert queue.post(ProgressEvent("late")) is False


def test_worker_question_is_answered_by_the_ui_thread():
    queue = EventQueue()
    notifier = Notifier(queue)  # created on this ("UI") thread
    answers = []
    worker = threading.Thread(target=lambda: answers.append(notifier.ask("Continue?")))
    worker.start()

    deadline = time.monotonic() + 5
    question = None
    while question is None and time.monotonic() < deadline:
        question = next(
            (e for e in queue.take_waiting_events() if isinstance(e, QuestionEvent)),
            None,
        )
        time.sleep(0.01)
    assert question is not None and question.text == "Continue?"
    question.give_answer(True)
    worker.join(5)
    assert answers == [True]


def test_ask_on_the_ui_thread_is_refused():
    notifier = Notifier(EventQueue())
    try:
        notifier.ask("Would block forever?")
    except RuntimeError as error:
        assert "UI thread" in str(error)
    else:
        raise AssertionError("ask() on the UI thread must raise")


def test_headless_ask_returns_the_default():
    assert Notifier().ask("Anyone there?", default=True) is True


def test_task_runner_delivers_the_result_on_the_ui_thread():
    queue = EventQueue()
    runner = TaskRunner(queue)
    results = []
    assert runner.start("add", lambda: 2 + 2, results.append)
    assert runner.is_busy
    assert runner.start("second", lambda: 0, results.append) is False  # one at a time
    run_callbacks(queue)
    assert results[0].succeeded and results[0].value == 4
    assert not runner.is_busy


def test_task_runner_hands_exceptions_to_on_done():
    queue = EventQueue()
    runner = TaskRunner(queue)
    results = []
    runner.start("divide", lambda: 1 / 0, results.append)
    run_callbacks(queue)
    assert not results[0].succeeded
    assert isinstance(results[0].error, ZeroDivisionError)


def test_wake_up_is_called_after_each_post_and_not_after_close():
    from m_wave.core.events import EventQueue, ProgressEvent

    calls = []
    queue = EventQueue()
    queue.set_wake_up(lambda: calls.append("woken"))
    queue.post(ProgressEvent("one"))
    queue.post(ProgressEvent("two"))
    queue.close()
    queue.post(ProgressEvent("dropped"))
    assert calls == ["woken", "woken"]
