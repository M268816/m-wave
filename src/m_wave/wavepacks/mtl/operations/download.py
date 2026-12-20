# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
Import the current effective MTL/CMD from ManGo.

How it works (there is no ManGo API, so this watches the Downloads folder):
    1. find the browser's download folder (Chrome/Edge custom folder, else ~/Downloads)
    2. remember which .xlsx files are already there
    3. open the ManGo link in the default browser; the user signs in if asked
    4. wait for a NEW .xlsx file, then wait until its size stops changing
    5. move it to <stored documents>/<document number>.xlsx and read its revision

The browser and the clock are passed in as functions so tests can run this
without a browser and without waiting.
"""

from __future__ import annotations

import json
import os
import shutil
import time
import webbrowser
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from m_wave.core.reporting.issues import RunStopped
from m_wave.core.reporting.reporter import Reporter

EXCEL_EXTENSION = ".xlsx"
DEFAULT_TIMEOUT_SECONDS = 90
POLL_INTERVAL_SECONDS = 1.0
STABLE_FOR_SECONDS = 2.0


@dataclass(frozen=True)
class DownloadedFile:
    stored_path: Path  # <stored documents>/<document number>.xlsx
    original_path: Path  # where the browser saved it (the file is moved from here)


def browser_download_folder(reporter: Reporter) -> Path:
    """The custom download folder set in Chrome or Edge, else ~/Downloads."""
    local_app_data = Path(os.environ.get("LOCALAPPDATA", Path.home()))
    preference_files = [
        local_app_data / "Google" / "Chrome" / "User Data" / "Default" / "Preferences",
        local_app_data / "Microsoft" / "Edge" / "User Data" / "Default" / "Preferences",
    ]
    for preference_file in preference_files:
        if not preference_file.is_file():
            continue
        try:
            preferences = json.loads(preference_file.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            reporter.debug.warning(f"Could not read {preference_file}: {error}")
            continue
        custom_folder = preferences.get("download", {}).get("default_directory")
        if custom_folder and Path(custom_folder).expanduser().is_dir():
            reporter.journal.info(f"Browser download folder: {custom_folder}")
            return Path(custom_folder).expanduser()
    default_folder = Path.home() / "Downloads"
    reporter.journal.info(f"Using the default download folder: {default_folder}")
    return default_folder


def excel_files_in(folder: Path) -> dict[str, int]:
    """{file name: size in bytes} for every .xlsx file in the folder."""
    files: dict[str, int] = {}
    try:
        for path in folder.iterdir():
            if path.is_file() and path.suffix.lower() == EXCEL_EXTENSION:
                files[path.name] = path.stat().st_size
    except OSError:
        pass  # a file vanished or is locked mid-download; the next poll sees it
    return files


def pick_new_file(
    before: dict[str, int], after: dict[str, int], document_number: str
) -> str | None:
    """
    The name of the file that appeared since ``before``. When several appeared,
    prefer the one whose name contains the document number, then the largest.
    """
    new_names = [name for name in after if name not in before]
    if not new_names:
        return None
    new_names.sort(key=lambda name: (document_number not in name, -after[name]))
    return new_names[0]


class MtlDownloader:
    def __init__(
        self,
        reporter: Reporter,
        download_url: str,
        document_number: str,
        stored_documents_dir: Path,
        open_url: Callable[[str], object] = webbrowser.open,
        sleep: Callable[[float], None] = time.sleep,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    ) -> None:
        self.reporter = reporter
        self.journal = reporter.journal
        self.download_url = download_url
        self.document_number = document_number
        self.stored_documents_dir = stored_documents_dir
        self.open_url = open_url
        self.sleep = sleep
        self.timeout_seconds = timeout_seconds

    def download(self, download_folder: Path | None = None) -> DownloadedFile:
        """Raises RunStopped if no new workbook appears before the timeout."""
        folder = download_folder or browser_download_folder(self.reporter)
        files_before = excel_files_in(folder)

        self.journal.info(f"Opening ManGo: {self.download_url}")
        self.reporter.notifier.progress("Waiting for the browser download...")
        self.open_url(self.download_url)

        new_file = self._wait_for_new_file(folder, files_before)
        self._wait_until_size_is_stable(new_file)

        # Always stored under the same name, so the next start finds it.
        self.stored_documents_dir.mkdir(parents=True, exist_ok=True)
        stored_path = (
            self.stored_documents_dir / f"{self.document_number}{EXCEL_EXTENSION}"
        )
        # Replace the previous import (moving onto an existing file fails on Windows).
        if stored_path.exists():
            self.journal.info(f"Replacing the previously imported {stored_path.name}")
            stored_path.unlink()
        shutil.move(new_file, stored_path)
        self.journal.info(f"Downloaded: {new_file}")
        self.journal.info(f"Moved to:   {stored_path}")
        return DownloadedFile(stored_path=stored_path, original_path=new_file)

    def _wait_for_new_file(self, folder: Path, files_before: dict[str, int]) -> Path:
        waited = 0.0
        while waited < self.timeout_seconds:
            self.sleep(POLL_INTERVAL_SECONDS)
            waited += POLL_INTERVAL_SECONDS
            new_name = pick_new_file(
                files_before, excel_files_in(folder), self.document_number
            )
            if new_name:
                return folder / new_name
            if int(waited) % 10 == 0:
                self.journal.info(
                    f"... waiting ({int(waited)}s of {int(self.timeout_seconds)}s)"
                )
                self.reporter.notifier.progress(
                    f"Waiting for the download ({int(waited)}s)",
                    min(waited / self.timeout_seconds * 100, 100),
                )
        raise RunStopped(
            "Waiting for the download",
            f"No new Excel file appeared in {folder} within "
            f"{int(self.timeout_seconds)} seconds. Check that you are signed in to "
            "ManGo and that the browser saves to this folder.",
        )

    def _wait_until_size_is_stable(self, path: Path) -> None:
        """Browsers write in chunks; wait until the size stops changing (or time runs out)."""
        previous_size = -1
        waited = 0.0
        while waited < self.timeout_seconds:
            try:
                size = path.stat().st_size
            except FileNotFoundError:
                size = -1
            if size == previous_size and size > 0:
                self.sleep(STABLE_FOR_SECONDS)
                return
            previous_size = size
            self.sleep(POLL_INTERVAL_SECONDS)
            waited += POLL_INTERVAL_SECONDS
        raise RunStopped(
            "Waiting for the download",
            f"{path.name} was still changing after {int(self.timeout_seconds)} seconds.",
        )
