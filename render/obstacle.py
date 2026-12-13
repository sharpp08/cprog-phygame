"""Obstacle / vegetation renderer (trees, rocks, shrines, waterfalls, ruins)."""
from __future__ import annotations

import math

import pygame

import config
from render.renderers import scale_sprite, shadow_blit

# Fraction of a vegetation sprite's height where the trunk meets the ground;
# rows below it never move in the wind.
SWAY_FOOT = 0.84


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
                dx = round(math.cos(radians) * length * 0.5)
                dy = round(math.sin(radians) * length * 0.5)
                pygame.draw.line(r.screen, (54, 43, 31),
                                 (int(cx - dx), int(cy - dy)),
                                 (int(cx + dx), int(cy + dy)), width + 2)
                pygame.draw.line(r.screen, (103, 76, 48),
                                 (cx - round(dx * 0.82), cy - round(dy * 0.82)),
                                 (cx + round(dx * 0.82), cy + round(dy * 0.82)), width)
                pygame.draw.circle(r.screen, (126, 94, 60),
                                   (int(cx + dx), int(cy + dy)), max(2, width // 2))
            else:
                for arm in range(3):
                    angle = (o.variant * 41 + arm * 57) * math.pi / 180.0
                    ex = cx + round(math.cos(angle) * (8 + arm * 3) * scale)
                    ey = cy + round(math.sin(angle) * (4 + arm) * scale)
                    pygame.draw.line(r.screen, (76, 67, 48),
                                     (int(cx), int(cy)), (int(ex), int(ey)),
                                     max(1, int(2 * scale)))
            return
        spr = scale_sprite(r.assets.sprite(o.kind, o.variant),
                           r._scaled_cache, r.cam.zoom * o.scale)
        angle_step = 0
        if o.kind in ("tree", "bush") and r.quality >= 1:
            gust = r.weather.gust
            energy = r.wind_energy()
            amp = 1.25 + (4.6 if o.kind == "tree" else 2.2) * energy
            sway = math.sin(r.sway_phase + o.x * 0.63 + o.y * 0.41) * amp
            lean = (gust * r.wind_lean_dir * energy
                    * (2.0 if o.kind == "tree" else 1.0))
            angle_step = int(round(sway - lean))
        cam = r.cam
        cx, cy = cam.iso_to_screen(o.x, o.y, 0.0)
        if cx < -160 or cx > r.W + 160 or cy < -180 or cy > r.H + 80:
            return
        if o.kind in ("tree", "shrine", "waterfall", "ruin", "rock",
                      "cabin", "tent", "bunker", "relay"):
            width = 30 if o.kind in ("rock", "tent") else (
                64 if o.kind == "cabin" else 48)
            shadow_blit(r, o.x, o.y, width, 70, o.z)
        # Whole-pixel offsets from the (whole-pixel) anchor keep the sprite
        # locked to the ground as the camera moves.
        dx = -(spr.get_width() // 2)
        dy = round(-o.z * config.SCALE_Z * cam.zoom + 8 * cam.zoom) - spr.get_height()
        if angle_step:
            spr, pad = self._swayed(spr, angle_step)
            dx -= pad
        r.screen.blit(spr, (cx + dx, cy + dy))

    def _swayed(self, spr, angle_step: int):
        """Return ``(surface, side_padding)``: ``spr`` bent by the wind.

        Rows are slid sideways in proportion to their height above the foot
        of the trunk.  Everything from the foot down (roots and the painted
        ground shadow) is copied unmoved, so only the upper part sways.
        """
        cache = self.r._tree_sway_cache
        key = (id(spr), angle_step)
        entry = cache.get(key)
        if entry is None:
            slope = math.tan(math.radians(angle_step * 1.15))
            w, h = spr.get_size()
            foot = int(h * SWAY_FOOT)
            pad = int(math.ceil(abs(slope) * foot)) + 1
            bent = pygame.Surface((w + pad * 2, h), pygame.SRCALPHA)
            for y in range(h):
                shift = round(slope * max(0, foot - y))
                bent.blit(spr, (pad - shift, y), (0, y, w, 1),
                          special_flags=pygame.BLEND_RGBA_MAX)
            entry = (bent, pad)
            cache[key] = entry
        return entry
