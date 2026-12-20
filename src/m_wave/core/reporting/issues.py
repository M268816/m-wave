# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
ReportIssue: one finding, listed in the PDF's issue table and in the journal.

Every WavePack uses this same class, so every PDF lists findings the same way.

    ReportIssue("Duplicate keys", "3 rows share the key TAG.A.", Severity.ERROR)
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Severity(str, Enum):
    INFO = "info"  # worth knowing, needs no action
    REVIEW = "review"  # a reviewer should look at this
    WARNING = "warning"  # something unusual that did not stop the run
    ERROR = "error"  # a check failed
    CRITICAL = "critical"  # the run could not be trusted or could not continue

    @property
    def label(self) -> str:
        return self.value.capitalize()


@dataclass(frozen=True)
class ReportIssue:
    check: str  # which check or step found it, e.g. "Duplicate keys"
    detail: str  # what was found, in a sentence the reader can act on
    severity: Severity = Severity.ERROR


class RunStopped(Exception):
    """
    Raise inside WavePack logic when the run cannot go on for a reason the
    user can fix (bad input, missing column, user said "Stop").

    The logic catches it once, adds ``issue`` to the PDF and ends the run as
    FAIL or ERRORED. Unexpected exceptions are NOT wrapped in this: they reach
    the run boundary, which writes an ERRORED PDF with the exception text.
    """

    def __init__(
        self, check: str, detail: str, severity: Severity = Severity.ERROR
    ) -> None:
        super().__init__(detail)
        self.issue = ReportIssue(check, detail, severity)
