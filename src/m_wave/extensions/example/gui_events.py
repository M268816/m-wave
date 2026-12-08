# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

from dataclasses import dataclass

from m_wave.core.gui_events import UIEvent


@dataclass(frozen=True)
class EventStatusExample(UIEvent):
    """
    Processor event to sumulate ui changes for strings.
    Updates the UI Status String
    """

    message: str


@dataclass(frozen=True)
class EventCountExample(UIEvent):
    """
    Processor event to simulate ui changes for integers.
    Updates the UI Row Count Integer
    """

    count: int
