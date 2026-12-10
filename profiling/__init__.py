"""Optional profiling tools for WHEN THE WOODS BLEED.

Provides lightweight, opt-in instrumentation that reports which subsystem
consumes the most time per frame, without adding per-frame overhead when
disabled.  Intended for diagnosing frame-time spikes after refactors.
"""
from __future__ import annotations
