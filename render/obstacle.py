"""Obstacle / vegetation renderer (trees, rocks, shrines, waterfalls, ruins)."""
from __future__ import annotations

import math

import pygame

import config
from render.renderers import scale_sprite, shadow_blit


class ObstacleRenderer:
    """Draws world obstacles with tree-sway, contact shadows and Z offsets."""

    def __init__(self, renderer) -> None:
        self.r = renderer

    def draw_obstacle(self, o) -> None:
        r = self.r
        if o.kind in ("fallen_log", "roots"):
            cam = r.cam
            cx, cy = cam.iso_to_screen(o.x, o.y, o.z)
            if not (-80 <= cx <= r.W + 80 and -80 <= cy <= r.H + 80):
                return
            scale = cam.zoom * o.scale
            if o.kind == "fallen_log":
                length = int(30 * scale)
                width = max(2, int(7 * scale))
                angle = ((o.variant * 37 + int(o.x * 13 + o.y * 7)) % 55) - 27
                radians = math.radians(angle)
                dx = math.cos(radians) * length * 0.5
                dy = math.sin(radians) * length * 0.5
                pygame.draw.line(r.screen, (54, 43, 31),
                                 (int(cx - dx), int(cy - dy)),
                                 (int(cx + dx), int(cy + dy)), width + 2)
                pygame.draw.line(r.screen, (103, 76, 48),
                                 (int(cx - dx * 0.82), int(cy - dy * 0.82)),
                                 (int(cx + dx * 0.82), int(cy + dy * 0.82)), width)
                pygame.draw.circle(r.screen, (126, 94, 60),
                                   (int(cx + dx), int(cy + dy)), max(2, width // 2))
            else:
                for arm in range(3):
                    angle = (o.variant * 41 + arm * 57) * math.pi / 180.0
                    ex = cx + math.cos(angle) * (8 + arm * 3) * scale
                    ey = cy + math.sin(angle) * (4 + arm) * scale
                    pygame.draw.line(r.screen, (76, 67, 48),
                                     (int(cx), int(cy)), (int(ex), int(ey)),
                                     max(1, int(2 * scale)))
            return
        spr = scale_sprite(r.assets.sprite(o.kind, o.variant),
                           r._scaled_cache, r.cam.zoom * o.scale)
        lean = 0
        if o.kind in ("tree", "bush") and r.quality >= 1:
            weather = getattr(r, "weather", None)
            gust = getattr(weather, "gust", 0.0) if weather else 0.0
            energy = getattr(weather, "wind_effect", 0.0) if weather else 0.0
            energy = min(1.0, energy + gust * 0.45)
            amp = 1.25 + (4.6 if o.kind == "tree" else 2.2) * energy
            speed = 1.15 + 0.95 * energy
            sway = int(round(math.sin(
                r.time * speed + o.x * 0.63 + o.y * 0.41) * amp))
            if sway:
                moved = r._tree_sway_cache.get((id(spr), sway))
                if moved is None:
                    moved = pygame.transform.rotate(spr, sway * 1.15)
                    r._tree_sway_cache[(id(spr), sway)] = moved
                spr = moved
            if gust > 0.05:
                wind_dir = getattr(weather, "wind_dir", 1.0) if weather else 1.0
                lean = int(round(gust * wind_dir * energy
                                 * (3.0 if o.kind == "tree" else 1.5)))
        cam = r.cam
        cx, cy = cam.iso_to_screen(o.x, o.y, 0.0)
        if cx < -160 or cx > r.W + 160 or cy < -180 or cy > r.H + 80:
            return
        if o.kind in ("tree", "shrine", "waterfall", "ruin", "rock",
                      "cabin", "tent", "bunker", "relay"):
            width = 30 if o.kind in ("rock", "tent") else (
                64 if o.kind == "cabin" else 48)
            shadow_blit(r, o.x, o.y, width, 70, o.z)
        oy = -o.z * config.SCALE_Z * cam.zoom
        r.screen.blit(spr, (cx - spr.get_width() / 2 + lean,
                             cy - spr.get_height() + oy + 8 * cam.zoom))
