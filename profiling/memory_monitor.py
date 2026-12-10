"""Memory and frame-pacing monitor (opt-in, no-op when disabled)."""
from __future__ import annotations

import time
from typing import Optional


def rss_mb() -> float:
    """Best-effort resident-set-size in MB (0.0 when unavailable)."""
    try:
        import resource
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0
    except (ImportError, AttributeError):
        return 0.0


class FramePaceMonitor:
    """Track frame-time stability: avg, p95, 1%-low and spike counts."""

    def __init__(self, window: int = 180) -> None:
        self.window = max(2, int(window))
        self._samples: list = []
        self._last = time.perf_counter()

    def sample(self) -> None:
        now = time.perf_counter()
        dt = now - self._last
        self._last = now
        self._samples.append(dt)
        if len(self._samples) > self.window:
            self._samples.pop(0)

    def stats(self) -> dict:
        s = sorted(self._samples)
        n = len(s)
        if n == 0:
            return {}
        avg = sum(s) / n
        p95 = s[int(n * 0.95)]
        p1 = s[int(n * 0.01)]
        spikes = sum(1 for d in s if d > max(avg * 3.0, 0.05))
        return {"frames": n, "avg_ms": avg * 1000.0,
                "p95_ms": p95 * 1000.0, "p1_low_ms": p1 * 1000.0,
                "fps": 1000.0 / avg, "spikes": spikes}

    def reset(self) -> None:
        self._samples.clear()
        self._last = time.perf_counter()
