"""Graphics quality presets for WHEN THE WOODS BLEED.

Each preset controls lightweight environment density, particles, and animation.
"""
from __future__ import annotations

from typing import Dict

import config


def _base() -> Dict:
    return {
        # particle / environment density multipliers
        "particles": 0.4,
        "fireflies": False,
        "water_anim": False,
        "mist": False,
        "sway": False,          # tree / foliage wind sway
    }


def specs_for(quality: int) -> Dict:
    """Return the full spec dict for a quality index (0=low .. 3=ultra)."""
    q = max(0, min(3, int(quality)))
    s = _base()
    if q >= 1:  # MEDIUM
        s.update(particles=0.7, fireflies=True, water_anim=True,
                 mist=True, sway=True,
)
    if q >= 2:  # HIGH
        s.update(particles=1.0)
    if q >= 3:  # ULTRA
        s.update(particles=1.4)
    return s


def enabled(quality: int, key: str) -> bool:
    """Convenience: is a boolean feature enabled at this quality?"""
    return bool(specs_for(quality).get(key, False))


def particle_scale(quality: int) -> float:
    return specs_for(quality)["particles"]



def quality_index(name: str) -> int:
    """Map a settings-menu name ("low".."ultra") to its index."""
    names = config.QUALITY
    return names.index(name) if name in names else 1
