"""Lightweight per-subsystem frame-time profiling.

``SystemProfiler`` is a no-op (constant-time) unless ``enabled``.  When
enabled it accumulates wall-clock time for each named subsystem each frame
and can emit a ranked report of where the time goes.  The cost of calling
``begin``/``end`` while disabled is a single attribute read.
"""
from __future__ import annotations

from typing import Dict, List, Tuple

import time


class SystemProfiler:
    """Accumulate and rank per-subsystem frame-time costs."""

    def __init__(self, enabled: bool = False, window: int = 120) -> None:
        self.enabled = bool(enabled)
        # ring buffer of (subsystem -> seconds) per frame
        self._buffer: List[Dict[str, float]] = []
        self._window = max(2, int(window))
        self._current: Dict[str, float] = {}
        self._frame_index = 0
        self._t0 = 0.0

    # ------------------------------------------------------------------
    def begin_frame(self) -> None:
        if not self.enabled:
            return
        self._frame_index += 1
        self._current = {}
        self._t0 = time.perf_counter()
        if len(self._buffer) >= self._window:
            self._buffer.pop(0)

    def record(self, name: str) -> None:
        """Record the elapsed wall-clock time since the last record call."""
        if not self.enabled:
            return
        now = time.perf_counter()
        self._current[name] = self._current.get(name, 0.0) + (now - self._t0)
        self._t0 = now

    def end_frame(self) -> None:
        if not self.enabled:
            return
        now = time.perf_counter()
        self._current["__total__"] = self._current.get("__total__", 0.0)
        self._buffer.append(self._current)

    # ------------------------------------------------------------------
    def subsystem_times(self) -> Dict[str, float]:
        """Average seconds-per-frame for each subsystem over the window."""
        if not self._buffer:
            return {}
        totals: Dict[str, float] = {}
        for frame in self._buffer:
            for name, secs in frame.items():
                if name != "__total__":
                    totals[name] = totals.get(name, 0.0) + secs
        n = len(self._buffer)
        return {k: v / n for k, v in totals.items()}

    def ranked(self, top: int = 8) -> List[Tuple[str, float, float]]:
        """Return ``(name, avg_ms, percent_of_total)`` ranked by cost."""
        times = self.subsystem_times()
        total = sum(times.values()) or 1.0
        rows = sorted(times.items(), key=lambda kv: kv[1], reverse=True)
        out = []
        for name, secs in rows[:top]:
            out.append((name, secs * 1000.0, 100.0 * secs / total))
        return out

    def report(self) -> str:
        lines = [f"[SystemProfiler] top subsystems (avg over {len(self._buffer)} frames)"]
        for name, ms, pct in self.ranked(8):
            lines.append(f"  {name:<20} {ms:8.3f} ms   {pct:5.1f}%")
        return "\n".join(lines)

    def reset(self) -> None:
        self._buffer.clear()
        self._current = {}
        self._frame_index = 0


# A module-level default so callers can instrument without passing a profiler.
DEFAULT_PROFILER = SystemProfiler(enabled=False)
