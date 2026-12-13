"""Shared, allocation-free sprite-cache helpers for the render subsystem.

Centralises the zoom-scaling, flip and shadow caches that previously lived
inline in :class:`engine.renderer.Renderer`.  Keeping the caches on the
facade (via these free functions) means the individual renderer modules
stay small and stateless while the expensive transforms are computed once
and reused across every frame and every renderer.
"""
from __future__ import annotations

import math
from typing import Optional, Tuple

import pygame


def cull_bounds(cam, W: int, H: int, pad: int = 2) -> Tuple[int, int, int, int]:
    """World-space AABB currently on screen (used to cull ground/obstacles)."""
    pts = [cam.screen_to_world(x, y, 0.0) for (x, y) in
           ((0, 0), (W, 0), (0, H), (W, H))]
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    minx = max(0, int(math.floor(min(xs))) - pad)
    miny = max(0, int(math.floor(min(ys))) - pad)
    maxx = int(math.ceil(max(xs))) + pad
    maxy = int(math.ceil(max(ys))) + pad
    return minx, miny, maxx, maxy


def scale_sprite(sprite: pygame.Surface, cache: dict, factor: float,
                 base: Optional[pygame.Surface] = None) -> pygame.Surface:
    """Return a cached, zoom-scaled copy of ``sprite``.

    ``cache`` is the owning Renderer's ``_scaled_cache`` dict, keyed by
    ``(id(sprite), zoom_quantised)``.  When the zoom is ~1 the original
    surface is returned untouched so static art is never re-scaled.
    """
    factor = float(factor)
    zq = round(factor, 2)
    if abs(zq - 1.0) < 0.02:
        return base if base is not None else sprite
    key = (id(sprite), zq)
    scaled = cache.get(key)
    if scaled is None:
        scaled = pygame.transform.smoothscale(
            sprite, (max(2, int(sprite.get_width() * zq)),
                     max(2, int(sprite.get_height() * zq))))
        cache[key] = scaled
    return scaled


def flip_frame(frame: pygame.Surface, cache: dict) -> pygame.Surface:
    """Cached horizontal flip of ``frame`` (used for left-facing sprites)."""
    key = id(frame)
    flipped = cache.get(key)
    if flipped is None:
        flipped = pygame.transform.flip(frame, True, False)
        cache[key] = flipped
    return flipped


def shadow_blit(renderer, x: float, y: float, size: float, alpha: int = 90,
                 z: float = 0.0) -> None:
    """Blit a cached elliptical contact shadow at a world position."""
    zoom = renderer.cam.zoom
    size = size * zoom
    key = (int(size), int(alpha))
    s = renderer._shadow_cache.get(key)
    if s is None:
        s = pygame.Surface((max(2, int(size)), max(2, int(size / 2))),
                           pygame.SRCALPHA)
        pygame.draw.ellipse(s, (0, 0, 0, alpha), s.get_rect())
        renderer._shadow_cache[key] = s
    cx, cy = renderer.cam.iso_to_screen(x, y, z)
    renderer.screen.blit(s, (cx - s.get_width() // 2,
                             cy - s.get_height() // 2 + round(4 * zoom)))


def white_flash(renderer, w: int, h: int, cx: int, cy: int, alpha: int) -> None:
    """Blit a cached white hit-flash rectangle (no per-frame allocation)."""
    key = (w, h)
    fs = renderer._flashes.get(key)
    if fs is None:
        fs = pygame.Surface((w, h), pygame.SRCALPHA)
        pygame.draw.ellipse(fs, (255, 255, 255, 255), (0, 0, w, h))
        renderer._flashes[key] = fs
    fs.set_alpha(max(0, min(255, alpha)))
    renderer.screen.blit(fs, (cx - w // 2, cy - h // 2))
