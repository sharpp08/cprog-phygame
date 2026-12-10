"""Hysteresis-based automatic graphics quality controller."""
from __future__ import annotations


class AutoQualityController:
    """Adjust visual quality only after sustained frame-work pressure.

    The preferred quality is a ceiling: Auto mode may step down under load
    and restore toward the user's selected preset after sustained headroom.
    It never changes simulation speed or gameplay rules.
    """

    def __init__(self, degrade_ms: float = 16.7,
                 recover_ms: float = 12.5, down_frames: int = 90,
                 up_frames: int = 480, cooldown_frames: int = 180) -> None:
        self.degrade_ms = max(1.0, float(degrade_ms))
        self.recover_ms = max(0.5, min(float(recover_ms), self.degrade_ms))
        self.down_frames = max(1, int(down_frames))
        self.up_frames = max(1, int(up_frames))
        self.cooldown_frames = max(0, int(cooldown_frames))
        self.reset()

    def reset(self, quality: int | None = None) -> None:
        self._slow_frames = 0
        self._fast_frames = 0
        self._cooldown = 0
        self.current_quality = (None if quality is None else
                                max(0, min(3, int(quality))))

    def update(self, frame_work_ms: float, preferred_quality: int,
               current_quality: int) -> int | None:
        preferred = max(0, min(3, int(preferred_quality)))
        current = max(0, min(3, int(current_quality)))
        self.current_quality = current
        if self._cooldown:
            self._cooldown -= 1
            return None

        sample = max(0.0, float(frame_work_ms))
        if sample >= self.degrade_ms:
            self._slow_frames += 1
            self._fast_frames = 0
        elif sample <= self.recover_ms:
            self._fast_frames += 1
            self._slow_frames = 0
        else:
            self._slow_frames = 0
            self._fast_frames = 0

        if self._slow_frames >= self.down_frames and current > 0:
            self._slow_frames = self._fast_frames = 0
            self._cooldown = self.cooldown_frames
            self.current_quality = current - 1
            return self.current_quality

        if self._fast_frames >= self.up_frames and current < preferred:
            self._slow_frames = self._fast_frames = 0
            self._cooldown = self.cooldown_frames
            self.current_quality = current + 1
            return self.current_quality
        return None
