"""Low-overhead frame pacing and process-memory diagnostics."""
from __future__ import annotations

from collections import deque
from typing import Deque
import os
import time


def rss_mb() -> float:
    """Return current resident memory in MiB when the platform exposes it."""
    try:
        import psutil
        return psutil.Process(os.getpid()).memory_info().rss / (1024.0 * 1024.0)
    except Exception:
        pass
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes

            class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
                _fields_ = [
                    ("cb", wintypes.DWORD),
                    ("PageFaultCount", wintypes.DWORD),
                    ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t),
                    ("PeakPagefileUsage", ctypes.c_size_t),
                ]

            counters = PROCESS_MEMORY_COUNTERS()
            counters.cb = ctypes.sizeof(counters)
            kernel32 = ctypes.windll.kernel32
            psapi = ctypes.windll.psapi
            kernel32.GetCurrentProcess.restype = wintypes.HANDLE
            psapi.GetProcessMemoryInfo.argtypes = [
                wintypes.HANDLE,
                ctypes.POINTER(PROCESS_MEMORY_COUNTERS),
                wintypes.DWORD,
            ]
            psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
            process = kernel32.GetCurrentProcess()
            ok = psapi.GetProcessMemoryInfo(
                process, ctypes.byref(counters), counters.cb)
            if ok:
                return counters.WorkingSetSize / (1024.0 * 1024.0)
        except Exception:
            pass
    return 0.0


class FramePaceMonitor:
    """Track actual frame cadence and useful pre-limiter workload separately."""

    def __init__(self, window: int = 240) -> None:
        self.window = max(30, int(window))
        self._samples: Deque[float] = deque(maxlen=self.window)
        self._work_samples: Deque[float] = deque(maxlen=self.window)

    def add_frame(self, seconds: float, work_seconds: float | None = None) -> None:
        self._samples.append(max(0.0, float(seconds)))
        if work_seconds is not None:
            self._work_samples.append(max(0.0, float(work_seconds)))

    def stats(self) -> dict:
        if not self._samples:
            return {}
        values = sorted(self._samples)
        count = len(values)
        avg = sum(values) / count
        p95 = values[min(count - 1, int((count - 1) * 0.95))]
        p99 = values[min(count - 1, int((count - 1) * 0.99))]
        work_avg = (sum(self._work_samples) / len(self._work_samples)
                    if self._work_samples else 0.0)
        return {
            "frames": count,
            "avg_ms": avg * 1000.0,
            "avg_work_ms": work_avg * 1000.0,
            "p95_ms": p95 * 1000.0,
            "p99_ms": p99 * 1000.0,
            "fps": 1.0 / avg if avg > 0 else 0.0,
            "one_percent_low_fps": 1.0 / p99 if p99 > 0 else 0.0,
            "memory_mb": rss_mb(),
        }

    def report(self) -> str:
        data = self.stats()
        if not data:
            return "[Performance] collecting frame samples..."
        return (
            "[Performance] "
            f"FPS={data['fps']:.1f}, "
            f"1%-low={data['one_percent_low_fps']:.1f}, "
            f"frame avg={data['avg_ms']:.2f} ms, "
            f"work avg={data['avg_work_ms']:.2f} ms, "
            f"p95={data['p95_ms']:.2f} ms, "
            f"p99={data['p99_ms']:.2f} ms, "
            f"RSS={data['memory_mb']:.0f} MiB "
            f"({data['frames']} frames)"
        )

    def reset(self) -> None:
        self._samples.clear()
        self._work_samples.clear()
