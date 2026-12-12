"""Lightweight camera-shake feedback without image post-processing."""
from __future__ import annotations

import math
from typing import Tuple


class ScreenShake:
    """Smooth camera shake with exponential decay.

    ``add(magnitude, duration)`` queues a shake; repeated calls within the
    same event ramp up intensity instead of restarting it.  ``offset()``
    returns the render-only pixel (dx, dy) for this frame.

    The shake holds no world state: it never moves the camera focus, actors
    or props.  The renderer applies the returned offset once to the camera
    projection and clears it at the end of the frame, so a finished shake
    leaves the view exactly where it started and repeated claps cannot
    accumulate drift.
    """

    def __init__(self) -> None:
        self._mag = 0.0
        self._decay = 0.0
        self._t = 0.0
        self._phase = 0.0
        self.dx = 0.0
        self.dy = 0.0

    def add(self, magnitude: float, duration: float = 0.4) -> None:
        """Raise the shake intensity (never below the current decay level)."""
        magnitude = max(0.0, float(magnitude))
        duration = max(0.05, float(duration))
        # A stronger event (a closer clap, a fresh hit) takes over the
        # envelope; a weaker one only extends the current shake. This keeps a
        # long thunderclap from being cut short by an earlier muzzle shake.
        if magnitude >= self._mag:
            self._mag = magnitude
            self._decay = 3.0 / duration
            self._t = duration
        else:
            self._t = max(self._t, duration)
        self._advance_offset()

    def update(self, dt: float) -> None:
        if self._t <= 0.0 or self._mag <= 0.0:
            self.reset()
            return
        dt = max(0.0, float(dt))
        self._t = max(0.0, self._t - dt)
        self._mag *= math.exp(-self._decay * dt)
        self._phase += dt * 47.0
        if self._t <= 0.0 or self._mag < 0.02:
            self.reset()
        else:
            self._advance_offset()

    def _advance_offset(self) -> None:
        amp = self._mag
        phase = self._phase
        self.dx = math.sin(phase * 1.31) * amp
        self.dy = math.cos(phase * 0.97) * amp * 0.7

    def reset(self) -> None:
        """Stop immediately and guarantee an exact zero render offset."""
        self._mag = 0.0
        self._decay = 0.0
        self._t = 0.0
        self.dx = 0.0
        self.dy = 0.0

    @property
    def active(self) -> bool:
        return self._mag >= 0.02

    def offset(self) -> Tuple[int, int]:
        if self._mag < 0.02:
            return (0, 0)
        return (int(round(self.dx)), int(round(self.dy)))
