# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
DebugLog: the developer's log. Written for you, not for reviewers.

One file per launch, in ``logs/<timestamp>_debug.log``. Attach it to bug reports.

Set up once, at the very start of ``main()``:

    DebugLog.setup(APP_PATHS.logs_dir)

Use anywhere:

    debug = DebugLog()
    debug.info("Loaded %s rows", row_count)          # %-style, not f-strings
    debug.error("Could not read the sheet", error=exc)  # adds the traceback

Every line shows time, level, thread, RUN ID, file, function and line number.
While a report is running the run ID column holds the report ID, so one search
pulls every line of one run out of a field log.

Also captured here automatically: every journal line, every pop-up and
question, and uncaught exceptions on any thread and in screen (Flet) handlers.
"""

from __future__ import annotations

import logging
import sys
import threading
from pathlib import Path
from typing import Any

from m_wave.core.app_info import file_timestamp

LINE_FORMAT = (
    "%(asctime)s|%(levelname)-8s|%(threadName)-12s|%(run_id)s|"
    "%(module)s.%(funcName)s:%(lineno)d|%(message)s"
)
CONSOLE_FORMAT = "%(levelname)-8s|%(module)s:%(lineno)d|%(message)s"
NO_RUN = "-"  # shown in the run ID column between runs
KEEP_NEWEST_LOG_FILES = 30
CHATTY_LIBRARIES = ("PIL", "matplotlib", "reportlab")
LOGGER_NAME = "m_wave"


class _RunIdFilter(logging.Filter):
    """Adds the current report ID to every log record. One run at a time."""

    current_run_id: str = NO_RUN

    def filter(self, record: logging.LogRecord) -> bool:
        record.run_id = _RunIdFilter.current_run_id
        return True


class DebugLog:
    """A small, friendly wrapper around Python's ``logging`` module."""

    _log_file: Path | None = None

    def __init__(self) -> None:
        self._logger = logging.getLogger(LOGGER_NAME)

    # ------------------------------------------------------------------
    # Writing
    # ------------------------------------------------------------------
    def debug(self, message: str, *args: Any, caller_depth: int = 1) -> None:
        self._write(logging.DEBUG, message, args, None, caller_depth)

    def info(self, message: str, *args: Any, caller_depth: int = 1) -> None:
        self._write(logging.INFO, message, args, None, caller_depth)

    def warning(self, message: str, *args: Any, caller_depth: int = 1) -> None:
        self._write(logging.WARNING, message, args, None, caller_depth)

    def error(
        self,
        message: str,
        *args: Any,
        error: BaseException | None = None,
        caller_depth: int = 1,
    ) -> None:
        """Pass ``error=`` (the caught exception) to log its full traceback."""
        self._write(logging.ERROR, message, args, error, caller_depth)

    def _write(
        self,
        level: int,
        message: str,
        args: tuple[Any, ...],
        error: BaseException | None,
        caller_depth: int,
    ) -> None:
        # caller_depth picks which line number the log shows: 1 = the code that
        # called debug()/info()/...; the Journal and Notifier pass 2 or 3 so the
        # log points at WavePack code, not at journal.py. +2 skips this method
        # and the public method that called it.
        self._logger.log(
            level, message, *args, exc_info=error, stacklevel=caller_depth + 2
        )

    # ------------------------------------------------------------------
    # Run ID
    # ------------------------------------------------------------------
    @staticmethod
    def set_run_id(run_id: str | None) -> None:
        """Called by the Reporter when a report starts (ID) and ends (None)."""
        _RunIdFilter.current_run_id = run_id or NO_RUN

    # ------------------------------------------------------------------
    # One-time setup
    # ------------------------------------------------------------------
    @classmethod
    def setup(cls, logs_dir: Path, console: bool = True) -> Path:
        """Create this launch's log file. Call once. Returns the file path."""
        if cls._log_file is not None:
            return cls._log_file

        logs_dir.mkdir(parents=True, exist_ok=True)
        log_file = logs_dir / f"{file_timestamp()}_debug.log"

        app_logger = logging.getLogger(LOGGER_NAME)
        app_logger.setLevel(logging.DEBUG)
        app_logger.propagate = False  # otherwise every line is written twice

        file_handler = logging.FileHandler(log_file, mode="w", encoding="utf-8")
        file_handler.setFormatter(logging.Formatter(LINE_FORMAT))
        file_handler.addFilter(_RunIdFilter())
        app_logger.addHandler(file_handler)

        if console:
            console_handler = logging.StreamHandler(sys.stderr)
            console_handler.setFormatter(logging.Formatter(CONSOLE_FORMAT))
            app_logger.addHandler(console_handler)

        # Warnings from third-party libraries go into the same file.
        root_logger = logging.getLogger()
        root_logger.addHandler(file_handler)
        root_logger.setLevel(logging.WARNING)
        for name in CHATTY_LIBRARIES:
            logging.getLogger(name).setLevel(logging.WARNING)
        logging.captureWarnings(True)

        cls._log_file = log_file
        cls._record_uncaught_exceptions()
        cls._delete_old_logs(logs_dir)
        DebugLog().info("Debug log started: %s", log_file)
        return log_file

    @classmethod
    def log_file(cls) -> Path | None:
        return cls._log_file

    @staticmethod
    def _record_uncaught_exceptions() -> None:
        debug = DebugLog()

        def on_crash(exc_type: Any, exc: BaseException, tb: Any) -> None:
            if issubclass(exc_type, KeyboardInterrupt):
                sys.__excepthook__(exc_type, exc, tb)
                return
            debug.error("The app crashed", error=exc)

        def on_thread_crash(args: threading.ExceptHookArgs) -> None:
            name = args.thread.name if args.thread else "?"
            debug.error("Thread '%s' crashed", name, error=args.exc_value)

        sys.excepthook = on_crash
        threading.excepthook = on_thread_crash

    @staticmethod
    def _delete_old_logs(logs_dir: Path) -> None:
        logs = sorted(logs_dir.glob("*_debug.log"), key=lambda p: p.stat().st_mtime)
        for old_log in logs[:-KEEP_NEWEST_LOG_FILES]:
            try:
                old_log.unlink()
            except OSError:
                pass
