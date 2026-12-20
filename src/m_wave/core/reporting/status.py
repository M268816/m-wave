# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""The overall result of one run. Shown on the PDF, in the journal and in pop-ups."""

from __future__ import annotations

from enum import Enum


class RunStatus(str, Enum):
    PASS = "pass"  # the run finished and found nothing wrong
    FAIL = "fail"  # the run finished and found problems a reviewer must see
    ERRORED = "errored"  # the run could not finish, so there is no full result
    NONE = "none"  # no result was recorded

    @property
    def label(self) -> str:
        return "NO RESULT" if self is RunStatus.NONE else self.name
