"""Lightweight camera-shake feedback without image post-processing."""
from __future__ import annotations

import math
from typing import Tuple

class ScreenShake:
    """Smooth camera shake with exponential decay.

    ``add(magnitude, duration)`` queues a shake; repeated calls within the
    same event ramp up intensity instead of restarting it.  ``offset(dt)``
    returns a pixel (dx, dy) to displace the scene by this frame.
    """

    def __init__(self) -> None:
        self._mag = 0.0
        self._decay = 0.0
        self._t = 0.0
        self._phase = 0.0

    def add(self, magnitude: float, duration: float = 0.4) -> None:
        """Raise the shake intensity (never below the current decay level)."""
        self._mag = max(self._mag, magnitude)
        self._decay = max(self._decay, magnitude / max(0.05, duration))
        self._t = max(self._t, duration)

    def update(self, dt: float) -> None:
        if self._t > 0.0:
            self._t -= dt
            amp = self._mag * math.exp(-self._decay * dt * 6.0)
            self._phase += dt * 47.0
            self._mag = amp
            if self._t <= 0.0 or amp < 0.02:
                self._mag = self._t = 0.0

    def offset(self) -> Tuple[int, int]:
        m = self._mag
        if m < 0.02:
            return (0, 0)
        a = self._phase
        return (int(round(math.sin(a * 1.31) * m)),
                int(round(math.cos(a * 0.97) * m * 0.7)))

