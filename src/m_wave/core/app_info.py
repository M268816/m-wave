# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
Facts about this run of the application, and the one way to write a timestamp.

Timestamps are always local time WITH the UTC offset, so a folder name such as
``2026-12-19T08_45_16-0500`` can never be mistaken for UTC.

    file_timestamp()          -> "2026-12-19T08_45_16-0500"   safe in file names
    DISPLAY_DATETIME_FORMAT   -> "19-Dec-2026 08:45:16"       for people to read
"""

from __future__ import annotations

import getpass
from datetime import datetime
from importlib.metadata import PackageNotFoundError, version

APP_NAME = "M-WAVE"
APP_FULL_NAME = "Workbook Automation & Verification Engine"

try:
    APP_VERSION = version("m-wave")
except PackageNotFoundError:  # running from a source folder that was not installed
    APP_VERSION = "0.0.0+unknown"

CURRENT_USER = getpass.getuser()

# No ':' so the text is valid in a Windows file name.
FILE_TIMESTAMP_FORMAT = "%Y-%m-%dT%H_%M_%S%z"
DISPLAY_DATETIME_FORMAT = "%d-%b-%Y %H:%M:%S"


def now_local() -> datetime:
    """The current local time, with its time zone attached."""
    return datetime.now().astimezone()


def file_timestamp(moment: datetime | None = None) -> str:
    """A timestamp for file and folder names. Always includes the UTC offset."""
    return (moment or now_local()).astimezone().strftime(FILE_TIMESTAMP_FORMAT)


def display_datetime(moment: datetime) -> str:
    """A timestamp for people to read, for example in the journal."""
    return moment.strftime(DISPLAY_DATETIME_FORMAT)
