# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.
"""
BusyIndicator: a small animated lambda that shows M-WAVE is still working.

The progress bar only moves when a percentage arrives. Between updates the
app can look frozen, so this indicator keeps moving while a run is active:
shake, spin, wobble, pause, repeat.

Flet animates property changes on the client (animate_rotation, animate_scale,
animate_offset). This class only sets the next target values on the event
loop, roughly every 70-650 ms, and never blocks it.
"""

from __future__ import annotations

import asyncio
import math
from dataclasses import dataclass

import flet as ft

IDLE_OPACITY = 0.35
PAUSE_BETWEEN_LOOPS_S = 0.5
FULL_TURN = 2 * math.pi


@dataclass(frozen=True)
class _Step:
    """One movement. Flet animates from the current values to these values."""

    duration_ms: int
    curve: ft.AnimationCurve
    turns: float = 0.0  # full turns added permanently (a spin)
    tilt: float = 0.0  # temporary lean from upright, in radians
    scale: float = 1.0
    shift_x: float = 0.0  # sideways shift, as a fraction of the control width


_EASE = ft.AnimationCurve.EASE_IN_OUT

_SHAKE = [_Step(70, _EASE, shift_x=shift) for shift in (0.12, -0.12, 0.08, -0.08, 0.0)]
_SPIN = [
    _Step(650, _EASE, turns=1, scale=1.1),
    _Step(150, ft.AnimationCurve.EASE_OUT),
]
_WOBBLE = [
    _Step(160, _EASE, tilt=0.35, scale=1.15),
    _Step(160, _EASE, tilt=-0.30, scale=1.15),
    _Step(160, _EASE, tilt=0.15, scale=1.05),
    _Step(350, ft.AnimationCurve.ELASTIC_OUT),
]
_SEQUENCE = (_SHAKE, _SPIN, _WOBBLE)


class BusyIndicator:
    def __init__(self, page: ft.Page, size: int = 22) -> None:
        self._page = page
        self._running = False
        self._generation = 0  # stops an old loop if start() is called again
        self._base_angle = 0.0  # grows by a full turn after every spin

        self.control = ft.Container(
            content=ft.Text(
                "λ",
                size=size,
                weight=ft.FontWeight.BOLD,
                color=ft.Colors.PRIMARY,  # follows the theme accent
            ),
            width=size + 12,
            height=size + 12,
            alignment=ft.Alignment.CENTER,
            opacity=IDLE_OPACITY,
            animate_opacity=ft.Animation(200, ft.AnimationCurve.EASE_OUT),
            tooltip="Working...",
        )

    @property
    def is_running(self) -> bool:
        return self._running

    def start(self) -> None:
        """Start animating. Safe to call on every progress event."""
        if self._running:
            return
        self._running = True
        self._generation += 1
        self.control.opacity = 1.0
        self._page.run_task(self._animate, self._generation)

    def stop(self) -> None:
        """Ease back to upright and fade. Safe to call when not running."""
        self._running = False
        # Settle on the nearest upright angle so it doesn't spin backwards.
        self._base_angle = round(self._base_angle / FULL_TURN) * FULL_TURN
        self._apply(_Step(250, ft.AnimationCurve.EASE_OUT))
        self.control.opacity = IDLE_OPACITY
        self._safe_update()

    async def _animate(self, generation: int) -> None:
        while self._is_current(generation):
            for group in _SEQUENCE:
                for step in group:
                    if not self._is_current(generation):
                        return
                    self._base_angle += step.turns * FULL_TURN
                    self._apply(step)
                    if not self._safe_update():
                        self._running = False
                        return
                    await asyncio.sleep(step.duration_ms / 1000)
            await asyncio.sleep(PAUSE_BETWEEN_LOOPS_S)

    def _is_current(self, generation: int) -> bool:
        return self._running and generation == self._generation

    def _apply(self, step: _Step) -> None:
        animation = ft.Animation(step.duration_ms, step.curve)
        control = self.control
        control.animate_rotation = animation
        control.animate_scale = animation
        control.animate_offset = animation
        control.rotate = ft.Rotate(
            self._base_angle + step.tilt, alignment=ft.Alignment.CENTER
        )
        control.scale = step.scale
        control.offset = ft.Offset(step.shift_x, 0)

    def _safe_update(self) -> bool:
        """Update the control; False if it is no longer on the page."""
        try:
            self.control.update()
        except (RuntimeError, AssertionError):
            return False
        return True
