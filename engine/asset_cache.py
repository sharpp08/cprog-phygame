"""Zoom-scaled surface cache shared by the asset subsystem.

Extracted from :class:`engine.asset_manager.AssetManager` so the caching
strategy (which sprites are scaled to which zoom, and the dedupe key) lives
in one narrow place.  ``AssetManager`` still owns the authoritative
``spr`` / ``variants`` / ``frames`` dictionaries; this cache only answers
"give me the zoom-scaled copy of a base surface".
"""
from __future__ import annotations

import pygame
from typing import Dict, Tuple


class ScaledSurfaceCache:
    """Deduplicated, zoom-quantised cache of scaled sprite copies.

    Keyed by ``(id(base_surface), zoom_quantised)`` so identical base art
    scaled to the same camera zoom is produced once and reused every frame.
    A zoom of ~1.0 returns the base surface itself (no work).
    """

    def __init__(self) -> None:
        self._cache: Dict[Tuple[int, float], pygame.Surface] = {}

    def get_or_scale(self, base: pygame.Surface, zoom: float,
                     name_key: str = "") -> pygame.Surface:
        zq = round(float(zoom), 2)
        if abs(zq - 1.0) < 0.02:
            return base
        key = (id(base), zq)
        surf = self._cache.get(key)
        if surf is None:
            w, h = base.get_size()
            surf = pygame.transform.smoothscale(
                base, (max(2, int(w * zq)), max(2, int(h * zq))))
            self._cache[key] = surf
        return surf

    def clear(self) -> None:
        self._cache.clear()
