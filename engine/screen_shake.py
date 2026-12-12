"""Lightweight camera-shake feedback without image post-processing."""
from __future__ import annotations

import math
from typing import Tuple


class ScreenShake:
    """Temporary, render-only camera shake.

    ``add(magnitude, duration)`` starts (or strengthens) a shake, ``update(dt)``
    advances it and ``offset()`` returns the whole-pixel ``(dx, dy)`` that the
    renderer applies *once* to the finished world frame.

    The shake owns no world state: it never touches the camera focus, object
    positions or collision data.  Its envelope reaches exactly zero at the end
    of ``duration`` and ``offset()`` then returns exactly ``(0, 0)``, so the
    view always settles back where it started and repeated claps cannot leave
    any residue behind.

    Set ``enabled = False`` to switch the effect off entirely.
    """

    # Oscillation rates (rad/s) for the two axes; unchanged from the original
    # feel of the effect.
    _RATE = 47.0

    def __init__(self) -> None:
        self.enabled = True
        self._peak = 0.0       # amplitude at the start of the current event
        self._dur = 0.0        # duration of the current event
        self._t = 0.0          # seconds left in the current event
        self._phase = 0.0

    # ------------------------------------------------------------------
    def _amplitude(self) -> float:
        """Current amplitude: eases from ``_peak`` down to exactly 0."""
        if self._t <= 0.0 or self._dur <= 0.0:
            return 0.0
        k = self._t / self._dur
        return self._peak * k * k

    def reset(self) -> None:
        """Stop immediately and return the view to rest."""
        self._peak = self._dur = self._t = 0.0

    # ------------------------------------------------------------------
    def add(self, magnitude: float, duration: float = 0.4) -> None:
        """Start a shake.  A weaker event never cuts a stronger one short."""
        if not self.enabled:
            return
        magnitude = max(0.0, float(magnitude))
        duration = max(0.05, float(duration))
        if magnitude >= self._amplitude():
            self._peak = magnitude
            self._dur = duration
            self._t = duration

    def update(self, dt: float) -> None:
        if self._t <= 0.0:
            return
        dt = max(0.0, float(dt))
        self._t -= dt
        self._phase += dt * self._RATE
        if self._t <= 0.0 or self._amplitude() < 0.02:
            self.reset()

    def offset(self) -> Tuple[int, int]:
        """Whole-pixel view offset for this frame; exactly (0, 0) at rest."""
        if not self.enabled:
            return (0, 0)
        m = self._amplitude()
        if m < 0.02:
            return (0, 0)
        a = self._phase
        return (int(round(math.sin(a * 1.31) * m)),
                int(round(math.cos(a * 0.97) * m * 0.7)))
